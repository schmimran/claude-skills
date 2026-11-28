#!/usr/bin/env python3
"""Make a moving draft from a video's scene file and timeline, then add sound to it. Run with the plugin's Python environment.

    animate.py init <workspace> <video> [--sketch N] [--formats ...]   source/ from a sketch version
    animate.py check <workspace> <video> [--formats ...]               timing and layout, nothing rendered
    animate.py render <workspace> <video> [--formats ...] [--look NAME] [--jobs N]
                      [--only 3,4 --from N]                            re-render some beats, reuse the rest of draft N
    animate.py music <workspace> <video> [--draft N]                   each music style alone, to choose from
    animate.py sound <workspace> <video> --draft N [--music NAME]      mix and add to copies of draft N's films

Every run writes a new numbered folder and never overwrites an earlier one.
The scene file is Python and is executed: only run a file written for this workspace.
Exit code 2 is a refusal; 3 means the drawing packages or ffmpeg are missing. See references/motion-guide.md.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context

sys.dont_write_bytecode = True
os.environ['PYTHONDONTWRITEBYTECODE'] = '1'        # worker processes inherit this
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import storyboard as SB                             # noqa: E402  (exits 3 when the packages are missing)
import skia                                         # noqa: E402
from engine import characters as C                  # noqa: E402
from engine.brand import Brand                      # noqa: E402
from engine.draw import EngineError                 # noqa: E402
from engine.film import Film                        # noqa: E402
from engine.timeline import (DEFAULT_TRANSITION, MAX_WORDS_PER_SECOND, MIN_CAPTION_SECONDS,  # noqa: E402
                             Timeline, TimelineError)

TIME_RE = re.compile(r'^\s*(\d+(?:\.\d+)?)\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)\s*s?\b')
DRAFT = 'draft-v'


class MissingTool(Exception):
    pass


def video_dir(workspace, video):
    ws = SB.require_workspace(workspace)
    if not SB.VIDEO_DIR_RE.match(video):
        raise EngineError('video must be a folder name under videos/')
    vdir = os.path.join(ws, 'videos', video)
    if not os.path.isdir(vdir):
        raise EngineError(f'no video folder videos/{video}')
    return ws, vdir


def check_formats(formats):
    if not formats or any(f not in SB.FORMATS for f in formats):
        raise EngineError(f'formats must be from: {", ".join(SB.FORMATS)}')


def init(workspace, video, sketch=None):
    ws, vdir = video_dir(workspace, video)
    board = os.path.join(vdir, 'storyboard')
    if sketch is None:
        sketch = SB.next_version(board, 'sketch-v') - 1
    scenes = os.path.join(board, f'sketch-v{sketch}', 'scenes.py')
    if not os.path.isfile(scenes):
        raise EngineError(f'no sketch version {sketch} with a scene file; draw a storyboard first')
    source = os.path.join(vdir, 'source')
    targets = [os.path.join(source, n) for n in ('scenes.py', 'timeline.json')]
    existing = [os.path.relpath(p, ws) for p in targets if os.path.exists(p)]
    if existing:
        raise EngineError(f'already there, not overwritten: {", ".join(existing)}')
    beats = SB.load_beats(scenes)
    entries, previous_end = [], None
    for b in beats:
        m = TIME_RE.match(str(b.get('time', '')))
        if not m or float(m[2]) <= float(m[1]):
            raise EngineError(f'beat {b["n"]} needs a "time" like "4-9 s" to build a timeline; found {b.get("time")!r}')
        start, end = float(m[1]), float(m[2])
        if previous_end is not None and abs(start - previous_end) > 0.01:
            raise EngineError(f'beat {b["n"]} starts at {start:g} s but the beat before ends at {previous_end:g} s')
        previous_end = end
        entry = dict(beat=b['n'], seconds=round(end - start, 3))
        if entries:
            entry['transition'] = dict(type=DEFAULT_TRANSITION[0], seconds=DEFAULT_TRANSITION[1])
        entries.append(entry)
    data = dict(version=1, fps=30, scenes=entries)
    timeline = Timeline(data)
    os.makedirs(source, exist_ok=True)
    shutil.copyfile(scenes, targets[0])
    with open(targets[1], 'x', encoding='utf-8') as fh:
        fh.write('{\n  "version": 1,\n  "fps": 30,\n  "scenes": [\n    ')
        fh.write(',\n    '.join(json.dumps(e) for e in entries))
        fh.write('\n  ]\n}\n')
    return dict(from_sketch=sketch, files=[os.path.relpath(p, ws) for p in targets],
                beats=len(entries), seconds=timeline.seconds)


def load(vdir, brand, fmt, folder='source'):
    timeline = Timeline.load(os.path.join(vdir, folder, 'timeline.json'))
    scenes = os.path.join(vdir, folder, 'scenes.py')
    if not os.path.isfile(scenes):
        raise EngineError('no source/scenes.py; run init first')
    if not os.path.realpath(scenes).startswith(os.path.realpath(vdir) + os.sep):
        raise EngineError('the scene file must be inside the video folder')
    return Film(brand, fmt, timeline, SB.load_beats(scenes))


def guarded(film, index, n, draw):
    """Run draw(), naming the beat, format and time when the scene file fails."""
    sc = film.timeline.scenes[index]
    try:
        return draw()
    except EngineError as e:
        raise EngineError(f'beat {sc.beat} ({film.fmt}): {e}')
    except Exception as e:
        raise EngineError(f'beat {sc.beat} ({film.fmt}) failed at {n / film.timeline.fps:.2f} s: {type(e).__name__}: {e}')


def sample_frame(film, index, n):
    return guarded(film, index, n, lambda: film.frame(index, n))


def check(workspace, video, formats=('landscape', 'portrait'), look=None):
    """Draw the end of every scene, to catch broken scenes and layout faults before a render."""
    check_formats(formats)
    ws, vdir = video_dir(workspace, video)
    brand = Brand.load(ws, look)
    issues, captioned, timeline = [], {}, None
    for fmt in formats:
        film = load(vdir, brand, fmt)
        timeline = film.timeline
        for i, sc in enumerate(timeline.scenes):
            last = sc.frames - 1                        # the end, where everything has arrived
            stage = guarded(film, i, last, lambda: film.scene(i, last / timeline.fps))
            if stage.captions:
                captioned[sc.beat] = stage.captions
            issues += [dict(beat=sc.beat, format=fmt, issue=m) for m in stage.issues]
            sample_frame(film, i, 0)
    for beat, secs in timeline.short_captions(captioned):
        issues.append(dict(beat=beat, format='all',
                           issue=f'caption shows for {secs:g} s, under {MIN_CAPTION_SECONDS:g} s'))
    for beat, rate in timeline.fast_captions(captioned):
        issues.append(dict(beat=beat, format='all',
                           issue=f'caption reads at {rate:g} words a second, over {MAX_WORDS_PER_SECOND:g}'))
    return dict(seconds=timeline.seconds, frames=timeline.frames, fps=timeline.fps,
                beats=[dict(beat=s.beat, start=round(s.start, 3), seconds=s.seconds,
                            transition=s.transition) for s in timeline.scenes],
                brand_warnings=brand.warnings, issues=issues)


def segment_name(index, beat):
    return f'{index + 1:02d}-beat-{beat:02d}.mp4'


def render_segment(job):
    """One scene to one file. Runs in a worker process, so it loads everything itself."""
    vdir, folder, ws, look, fmt, index, out, ffmpeg = job
    film = load(vdir, Brand.load(ws, look), fmt, folder)
    sc = film.timeline.scenes[index]
    size = SB.FORMATS[fmt]
    cmd = [ffmpeg, '-nostdin', '-n', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgra',
           '-s', f'{size["W"]}x{size["H"]}', '-r', str(film.timeline.fps), '-i', '-', '-an',
           '-c:v', 'libx264', '-crf', '18', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', out]
    issues, cues = {}, set()
    began = time.time()
    with tempfile.TemporaryFile() as log:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=log)
        try:
            for n in range(sc.frames):
                img, found, appearing = sample_frame(film, index, n)
                cues.update(appearing)
                for beat, message in found:
                    if beat == sc.beat:
                        issues[message] = True
                proc.stdin.write(img.toarray(colorType=skia.kBGRA_8888_ColorType).tobytes())
            proc.stdin.close()
        except BrokenPipeError:
            pass
        except BaseException:
            proc.kill()
            proc.wait()
            raise
        if proc.wait() != 0:
            log.seek(0)
            raise EngineError(f'ffmpeg failed on beat {sc.beat} ({fmt}): {log.read().decode(errors="replace")[-600:]}')
    return dict(format=fmt, index=index, beat=sc.beat, issues=list(issues), cues=sorted(cues),
                render_seconds=round(time.time() - began, 2))


def concat(ffmpeg, files, out):
    with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False) as fh:
        for f in files:
            escaped = f.replace("'", "'\\''")
            fh.write(f"file '{escaped}'\n")
        listing = fh.name
    try:
        p = subprocess.run([ffmpeg, '-nostdin', '-n', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', listing,
                            '-c', 'copy', '-movflags', '+faststart', out], capture_output=True, text=True)
        if p.returncode:
            raise EngineError(f'ffmpeg could not join the segments: {p.stderr[-600:]}')
    finally:
        os.unlink(listing)


def with_followers(timeline, beats):
    """A scene that transitions in shows the scene before it, so it changes when that one does."""
    out = set(beats)
    for before, after in zip(timeline.scenes, timeline.scenes[1:]):
        if before.beat in beats and after.transition_frames:
            out.add(after.beat)
    return out


def reusable(parent, number, formats, look, timeline, only):
    """The earlier draft to copy untouched segments from, after checking it still matches."""
    prev = os.path.join(parent, f'{DRAFT}{number}')
    try:
        with open(os.path.join(prev, 'report.json'), encoding='utf-8') as fh:
            report = json.load(fh)
    except (OSError, ValueError):
        raise EngineError(f'draft {number} has no readable report to reuse')
    if report.get('look') != look:
        raise EngineError(f'draft {number} was rendered with a different look')
    keys = report.get('segment_keys') or []
    for fmt in formats:
        if fmt not in report.get('formats', []):
            raise EngineError(f'draft {number} has no {fmt} render to reuse')
        for i, sc in enumerate(timeline.scenes):
            if sc.beat in only:
                continue
            if i >= len(keys) or keys[i] != sc.key():
                raise EngineError(f'beat {sc.beat} has changed timing since draft {number}; add it to --only')
            if not os.path.isfile(os.path.join(prev, 'segments', fmt, segment_name(i, sc.beat))):
                raise EngineError(f'draft {number} is missing the {fmt} segment for beat {sc.beat}')
    for fmt in formats:
        for sc in timeline.scenes:
            if sc.beat not in only and segment_record(report, fmt, sc.beat) is None:
                raise EngineError(f'draft {number} has no record of the {fmt} segment for beat {sc.beat}; render it all')
    return prev, report


def segment_record(report, fmt, beat):
    for s in report.get('segments') or []:
        if s.get('format') == fmt and s.get('beat') == beat and isinstance(s.get('cues'), list):
            return s
    return None


def render(workspace, video, formats=('landscape', 'portrait'), look=None, jobs=None, only=None, source_draft=None):
    check_formats(formats)
    if (only is None) != (source_draft is None):
        raise EngineError('--only and --from go together')
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        raise MissingTool('ffmpeg is not on PATH')
    began = time.time()
    summary = check(workspace, video, formats, look)    # a broken scene stops here, before any file is written
    ws, vdir = video_dir(workspace, video)
    timeline = Timeline.load(os.path.join(vdir, 'source', 'timeline.json'))
    parent = os.path.join(vdir, 'renders')
    prev, added = None, []
    if only is not None:
        unknown = sorted(set(only) - {s.beat for s in timeline.scenes})
        if unknown:
            raise EngineError(f'no such beat: {", ".join(map(str, unknown))}')
        asked = set(only)
        only = with_followers(timeline, asked)
        added = sorted(only - asked)
        prev, earlier = reusable(parent, source_draft, formats, look, timeline, only)
    n = SB.next_version(parent, DRAFT)
    out = os.path.join(parent, f'{DRAFT}{n}')
    partial = out + '.partial'
    try:
        os.makedirs(partial)
    except FileExistsError:
        raise EngineError(f'{os.path.relpath(partial, ws)} is left from an interrupted render; remove it first')
    try:
        for name in ('scenes.py', 'timeline.json'):
            shutil.copyfile(os.path.join(vdir, 'source', name), os.path.join(partial, name))
        # workers read the draft's own copies, so an edit made during a render cannot mix versions
        folder = os.path.relpath(partial, vdir)
        todo, reused, kept = [], [], []
        for fmt in formats:
            os.makedirs(os.path.join(partial, 'segments', fmt))
            for i, sc in enumerate(timeline.scenes):
                target = os.path.join(partial, 'segments', fmt, segment_name(i, sc.beat))
                if prev and sc.beat not in only:
                    shutil.copyfile(os.path.join(prev, 'segments', fmt, segment_name(i, sc.beat)), target)
                    reused.append(dict(format=fmt, beat=sc.beat))
                    kept.append(segment_record(earlier, fmt, sc.beat))
                else:
                    todo.append((vdir, folder, ws, look, fmt, i, target, ffmpeg))
        jobs = jobs or min(4, os.cpu_count() or 1)
        if jobs > 1 and len(todo) > 1:
            with ProcessPoolExecutor(max_workers=jobs, mp_context=get_context('spawn')) as pool:
                done = list(pool.map(render_segment, todo))
        else:
            done = [render_segment(j) for j in todo]
        films = []
        for fmt in formats:
            name = f'{video}-{fmt}.mp4'
            concat(ffmpeg, [os.path.join(partial, 'segments', fmt, segment_name(i, s.beat))
                            for i, s in enumerate(timeline.scenes)], os.path.join(partial, name))
            films.append(name)
        issues = [i for i in summary['issues'] if i['format'] == 'all']
        records = kept + [{k: d[k] for k in ('format', 'beat', 'issues', 'cues', 'render_seconds')} for d in done]
        issues += [dict(beat=d['beat'], format=d['format'], issue=m) for d in records for m in d['issues']]
        report = dict(version=n, video=video, look=look, formats=list(formats), fps=timeline.fps,
                      frames=timeline.frames, seconds=timeline.seconds, sound=False, films=films,
                      segment_keys=[s.key() for s in timeline.scenes],
                      reused_from=source_draft, reused=reused, also_rendered=added,
                      segments=records,
                      jobs=jobs, wall_seconds=round(time.time() - began, 1),
                      brand_warnings=summary['brand_warnings'], issues=issues)
        with open(os.path.join(partial, 'report.json'), 'x', encoding='utf-8') as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
            fh.write('\n')
        os.rename(partial, out)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)     # only the folder this run made
        raise
    rel = os.path.relpath(out, ws)
    return dict(folder=rel, films=[os.path.join(rel, f) for f in films], seconds=timeline.seconds,
                wall_seconds=report['wall_seconds'], rendered=len(done), reused=len(reused), also_rendered=added,
                sound=False, brand_warnings=report['brand_warnings'], issues=issues)


def sound_tools():
    try:
        from engine import sound
    except ImportError as e:
        raise MissingTool(f'sound packages are missing in this Python ({e}). See references/engine-guide.md')
    return sound


def sound_settings(vdir):
    """source/sound.json, all optional: {"music": "calm", "energy": {"3": "low"}, "effects": true}."""
    path = os.path.join(vdir, 'source', 'sound.json')
    if not os.path.exists(path):
        return dict(music=None, energy={}, effects=True)
    try:
        with open(path, encoding='utf-8') as fh:
            data = json.load(fh)
        unknown = sorted(set(data) - {'music', 'energy', 'effects'})
        energy = {int(k): v for k, v in (data.get('energy') or {}).items()}
    except (OSError, ValueError, AttributeError, TypeError) as e:
        raise EngineError(f'source/sound.json is not usable: {e}')
    if not isinstance(data.get('music'), (str, type(None))):
        raise EngineError('source/sound.json "music" must be the name of a style')
    if unknown:
        raise EngineError(f'source/sound.json has unknown settings: {", ".join(unknown)}')
    if not isinstance(data.get('effects', True), bool):
        raise EngineError('source/sound.json "effects" must be true or false')
    return dict(music=data.get('music'), energy=energy, effects=data.get('effects', True))


def loudness(ffmpeg, path):
    p = subprocess.run([ffmpeg, '-nostdin', '-hide_banner', '-i', path, '-af', 'ebur128', '-f', 'null', '-'],
                       capture_output=True, text=True)
    found = re.findall(r'\bI:\s*(-?\d+(?:\.\d+)?) LUFS', p.stderr)
    return float(found[-1]) if p.returncode == 0 and found else None


def draft(workspace, video, number):
    ws, vdir = video_dir(workspace, video)
    folder = os.path.join('renders', f'{DRAFT}{number}')
    try:
        with open(os.path.join(vdir, folder, 'report.json'), encoding='utf-8') as fh:
            report = json.load(fh)
    except (OSError, ValueError):
        raise EngineError(f'there is no finished draft {number}')
    return ws, vdir, folder, report


def new_folder(parent, prefix):
    n = SB.next_version(parent, prefix)
    out = os.path.join(parent, f'{prefix}{n}')
    try:
        os.makedirs(out + '.partial')
    except FileExistsError:
        raise EngineError(f'{out}.partial is left from an interrupted run; remove it first')
    return n, out


def music_options(workspace, video, number):
    """Each music style alone, as audio, so one can be chosen before it goes on picture."""
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        raise MissingTool('ffmpeg is not on PATH')
    S = sound_tools()
    if number is None:                      # before any draft, e.g. at the animation storyboard
        ws, vdir = video_dir(workspace, video)
        folder, parent = 'source', os.path.join(vdir, 'audio')
    else:
        ws, vdir, folder, _ = draft(workspace, video, number)
        parent = os.path.join(vdir, folder)
    settings = sound_settings(vdir)
    try:
        timeline = Timeline.load(os.path.join(vdir, folder, 'timeline.json'))
    except TimelineError as e:
        raise EngineError(str(e))
    _, out = new_folder(parent, 'music-options-v')
    partial = out + '.partial'
    try:
        options = []
        for name, style in S.STYLES.items():
            bed = S.music(timeline, name, settings['energy'])
            bed = bed * (10 ** (-3 / 20) / max(abs(bed).max(), 1e-9))
            wav = os.path.join(partial, f'music-{name}.wav')
            S.save(wav, bed)
            m4a = os.path.join(partial, f'music-{name}.m4a')
            p = subprocess.run([ffmpeg, '-nostdin', '-n', '-loglevel', 'error', '-i', wav, '-c:a', 'aac', '-b:a', '192k', m4a],
                               capture_output=True, text=True)
            if p.returncode:
                raise EngineError(f'ffmpeg could not encode {name}: {p.stderr[-400:]}')
            os.unlink(wav)
            options.append(dict(music=name, about=style['about'], file=f'music-{name}.m4a'))
        os.rename(partial, out)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    rel = os.path.relpath(out, ws)
    return dict(folder=rel, options=[dict(o, file=os.path.join(rel, o['file'])) for o in options])


def add_sound(workspace, video, number, music=None):
    """Mix sound for a finished draft and put it on a copy of each film. Picture is not re-encoded."""
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        raise MissingTool('ffmpeg is not on PATH')
    S = sound_tools()
    ws, vdir, folder, report = draft(workspace, video, number)
    settings = sound_settings(vdir)
    music = music or settings['music']
    if music not in S.STYLES:
        raise EngineError(f'choose the music with --music or in source/sound.json: {", ".join(S.STYLES)}')
    try:
        timeline = Timeline.load(os.path.join(vdir, folder, 'timeline.json'))
    except TimelineError as e:
        raise EngineError(str(e))
    # cues recorded as each segment was drawn, so effects match the picture even where segments were reused
    cues = {}
    for sc in timeline.scenes:
        record = segment_record(report, report['formats'][0], sc.beat)
        if record is None:
            raise EngineError(f'draft {number} has no cue record for beat {sc.beat}; render a new draft')
        cues[sc.beat] = record['cues']
    speakers = sorted({who for s in timeline.scenes for who in s.syllables})
    pitches = {who: S.voice_pitch(who, C.load(ws, who)['voice_pitch']) for who in speakers}
    bed = S.music(timeline, music, settings['energy'])
    voice, spans = S.voices(timeline, pitches)
    fx, effect_count = S.effects(timeline, cues if settings['effects'] else {})
    if not settings['effects']:
        fx, effect_count = fx * 0, 0
    total, measured = S.mix(bed, voice, fx, spans)
    parent = os.path.join(vdir, folder)
    n, out = new_folder(parent, 'sound-v')
    partial = out + '.partial'
    try:
        wav = os.path.join(partial, f'mix-{music}.wav')
        S.save(wav, total)
        films = []
        for fmt in report['formats']:
            picture = os.path.join(parent, f'{video}-{fmt}.mp4')
            name = f'{video}-{fmt}-{music}.mp4'
            p = subprocess.run([ffmpeg, '-nostdin', '-n', '-loglevel', 'error', '-i', picture, '-i', wav,
                                '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
                                '-movflags', '+faststart', os.path.join(partial, name)], capture_output=True, text=True)
            if p.returncode:
                raise EngineError(f'ffmpeg could not add sound to the {fmt} film: {p.stderr[-400:]}')
            films.append(name)
        measured['loudness_lufs'] = loudness(ffmpeg, wav)
        issues = []
        if spans and not 10 <= measured['voice_over_music_db'] <= 16:
            issues.append(f'voices sit {measured["voice_over_music_db"]} dB over the music; aim for 10 to 16')
        if measured['loudness_lufs'] is None:
            issues.append('loudness could not be measured')
        elif not -22 <= measured['loudness_lufs'] <= -12:
            issues.append(f'loudness is {measured["loudness_lufs"]} LUFS, outside -22 to -12')
        result = dict(version=n, draft=number, music=music, energy=S.energies(timeline, settings['energy']),
                      voices=pitches, effects=effect_count, seconds=timeline.seconds, measured=measured,
                      films=films, issues=issues, heard=False)
        with open(os.path.join(partial, 'report.json'), 'x', encoding='utf-8') as fh:
            json.dump(result, fh, indent=2, ensure_ascii=False)
            fh.write('\n')
        os.rename(partial, out)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    rel = os.path.relpath(out, ws)
    return dict(result, folder=rel, films=[os.path.join(rel, f) for f in films])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('init'); p.add_argument('workspace'); p.add_argument('video'); p.add_argument('--sketch', type=int)
    for name in ('check', 'render'):
        p = sub.add_parser(name); p.add_argument('workspace'); p.add_argument('video')
        p.add_argument('--formats', default='landscape,portrait'); p.add_argument('--look')
    p.add_argument('--jobs', type=int); p.add_argument('--only'); p.add_argument('--from', dest='source', type=int)
    for name in ('music', 'sound'):
        q = sub.add_parser(name); q.add_argument('workspace'); q.add_argument('video')
        q.add_argument('--draft', type=int, required=name == 'sound')
    q.add_argument('--music')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'init':
            out = init(a.workspace, a.video, a.sketch)
        elif a.cmd == 'music':
            out = music_options(a.workspace, a.video, a.draft)
        elif a.cmd == 'sound':
            out = add_sound(a.workspace, a.video, a.draft, a.music)
        else:
            formats = [x.strip() for x in a.formats.split(',') if x.strip()]
            if a.cmd == 'check':
                out = check(a.workspace, a.video, formats, a.look)
            else:
                only = None
                if a.only is not None:
                    try:
                        only = [int(x) for x in a.only.split(',')]
                    except ValueError:
                        raise EngineError('--only takes beat numbers, like 3,4')
                if a.jobs is not None and not 1 <= a.jobs <= 32:
                    raise EngineError('--jobs must be from 1 to 32')
                out = render(a.workspace, a.video, formats, a.look, a.jobs, only, a.source)
    except MissingTool as e:
        print(json.dumps(dict(error=str(e))), file=sys.stderr)
        return 3
    except (EngineError, TimelineError) as e:
        print(json.dumps(dict(error=str(e)), ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
