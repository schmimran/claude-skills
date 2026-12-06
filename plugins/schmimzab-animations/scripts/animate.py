#!/usr/bin/env python3
"""Make a moving draft from a video's scene file and timeline, then add sound to it. Run with the plugin's Python environment.

    animate.py init <workspace> <video> [--sketch N] [--energy low|mid|high]   source/ from a sketch
    animate.py check <workspace> <video> [--formats ...]               timing and layout, nothing rendered
    animate.py render <workspace> <video> [--formats ... | --all] [--look NAME] [--jobs N]
                      [--only 3,4 --from N]                            re-render some beats, reuse the rest of draft N
    animate.py music <workspace> <video> [--draft N]                   each music style alone, to choose from
    animate.py voice <workspace> <character>                           a character's voice in each mood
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
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from multiprocessing import get_context

sys.dont_write_bytecode = True
os.environ['PYTHONDONTWRITEBYTECODE'] = '1'        # worker processes inherit this
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import storyboard as SB                             # noqa: E402  (exits 3 when the packages are missing)
import skia                                         # noqa: E402
import video_frames as VF                           # noqa: E402
from engine import characters as C                  # noqa: E402
from engine.brand import Brand                      # noqa: E402
from engine.draw import EngineError                 # noqa: E402
from engine.film import Film                        # noqa: E402
from engine.timeline import (ENERGIES, MAX_WORDS_PER_SECOND, MIN_CAPTION_SECONDS, SOUND_KEYS,  # noqa: E402
                             Timeline, TimelineError, dumps)

TIME_RE = re.compile(r'^\s*(\d+(?:\.\d+)?)\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)\s*s?\b')
DRAFT = 'draft-v'
SOURCE_FILES = ('scenes.py', 'timeline.json')       # copied beside whatever is made from them


class MissingTool(Exception):
    pass


def ffmpeg_path():
    try:
        return VF.tool('ffmpeg')
    except VF.Fail:
        raise MissingTool('ffmpeg is not on PATH')


def run_ffmpeg(ffmpeg, args, what):
    """One ffmpeg run that never overwrites; `what` completes "ffmpeg could not ..."."""
    p = subprocess.run([ffmpeg, '-nostdin', '-n', '-loglevel', 'error', *args], capture_output=True, text=True)
    if p.returncode:
        raise EngineError(f'ffmpeg could not {what}: {p.stderr[-600:]}')


def encode_m4a(ffmpeg, wav, target, what):
    run_ffmpeg(ffmpeg, ['-i', wav, '-c:a', 'aac', '-b:a', '192k', target], what)


def read_json(path, what):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError) as e:
        raise EngineError(f'cannot read {what}: {e}')


def write_json(path, data):
    with open(path, 'x', encoding='utf-8') as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write('\n')


def build(parent, prefix, fill):
    """Make parent/<prefix>N through a .partial folder, so a failed run leaves nothing behind.
    fill(folder, N) writes into it. Returns (N, final folder, what fill returned)."""
    n = SB.next_version(parent, prefix)
    out = os.path.join(parent, f'{prefix}{n}')
    partial = out + '.partial'
    try:
        os.makedirs(partial)
    except FileExistsError:
        raise EngineError(f'{partial} is left from an interrupted run; remove it first')
    try:
        result = fill(partial, n)
        os.rename(partial, out)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)     # only the folder this run made
        raise
    return n, out, result


def init(workspace, video, sketch=None, energy=None):
    ws, vdir = SB.video_dir(workspace, video)
    board = os.path.join(vdir, 'storyboard')
    if sketch is None:
        sketch = SB.next_version(board, 'sketch-v') - 1
    scenes = os.path.join(board, f'sketch-v{sketch}', 'scenes.py')
    if not os.path.isfile(scenes):
        raise EngineError(f'no sketch version {sketch} with a scene file; draw a storyboard first')
    source = os.path.join(vdir, 'source')
    targets = [os.path.join(source, n) for n in SOURCE_FILES]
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
        entries.append(dict(beat=b['n'], seconds=round(end - start, 3)))
    data = dict(version=1, fps=30, scenes=entries)
    if energy:
        data['energy'] = energy
    timeline = Timeline(data)
    os.makedirs(source, exist_ok=True)
    shutil.copyfile(scenes, targets[0])
    with open(targets[1], 'x', encoding='utf-8') as fh:
        fh.write(dumps(data))
    return dict(from_sketch=sketch, files=[os.path.relpath(p, ws) for p in targets],
                beats=len(entries), seconds=timeline.seconds)


def outputs(vdir):
    """The video's recorded main version and variants from state.json, or (None, [])."""
    path = os.path.join(vdir, 'state.json')
    if not os.path.isfile(path):
        return None, []
    state = read_json(path, 'state.json')
    return state.get('main'), state.get('variants') or []


def wanted_outputs(workspace, video, formats, look, every=False):
    """Formats and look to draw. Named ones win; otherwise the recorded main version, with `every` adding
    the shapes of variants that share the look; with nothing recorded, landscape and portrait."""
    _, vdir = SB.video_dir(workspace, video)
    main, variants = outputs(vdir)
    if look is None and main:
        look = main.get('look')                     # --look overrides; naming shapes does not
    if formats is None:
        if not main:
            formats = ['landscape', 'portrait']
        else:
            formats = [main['format']]
            if every:
                formats += [v['format'] for v in variants if v.get('look') == look]
            formats = list(dict.fromkeys(formats))
    return formats, look


def load(vdir, brand, fmt, folder='source'):
    timeline = Timeline.load(os.path.join(vdir, folder, 'timeline.json'))
    scenes = os.path.join(vdir, folder, 'scenes.py')
    if not os.path.isfile(scenes):
        raise EngineError('no source/scenes.py; run init first')
    if not os.path.realpath(scenes).startswith(os.path.realpath(vdir) + os.sep):
        raise EngineError('the scene file must be inside the video folder')
    return Film(brand, fmt, timeline, SB.load_beats(scenes))


def check(workspace, video, formats=None, look=None):
    """Draw the end of every scene, to catch broken scenes and layout faults before a render."""
    formats, look = wanted_outputs(workspace, video, formats, look, every=True)
    SB.check_formats(formats)
    ws, vdir = SB.video_dir(workspace, video)
    brand = Brand.load(ws, look)
    issues, captioned, timeline = [], {}, None
    for fmt in formats:
        film = load(vdir, brand, fmt)
        timeline = film.timeline
        for i, sc in enumerate(timeline.scenes):
            stage = film.settled(i)
            if stage.captions:
                captioned[sc.beat] = stage.captions
            issues += [dict(beat=sc.beat, format=fmt, issue=m) for m in stage.issues]
            film.frame(i, 0)
    for beat, secs in timeline.short_captions(captioned):
        issues.append(dict(beat=beat, format='all',
                           issue=f'caption shows for {secs:g} s, under {MIN_CAPTION_SECONDS:g} s'))
    for beat, rate in timeline.fast_captions(captioned):
        issues.append(dict(beat=beat, format='all',
                           issue=f'caption reads at {rate:g} words a second, over {MAX_WORDS_PER_SECOND:g}'))
    return dict(seconds=timeline.seconds, frames=timeline.frames, fps=timeline.fps, energy=timeline.energy,
                beats=[dict(beat=s.beat, start=round(s.start, 3), seconds=s.seconds, transition=s.transition,
                            energy=s.energy, pause=s.pause and list(s.pause), rate=s.rate) for s in timeline.scenes],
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
                img, found, appearing = film.frame(index, n)
                cues.update(appearing)
                issues.update((message, True) for _, message in found)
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
        run_ffmpeg(ffmpeg, ['-f', 'concat', '-safe', '0', '-i', listing, '-c', 'copy', '-movflags', '+faststart', out],
                   'join the segments')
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
    report = read_json(os.path.join(prev, 'report.json'), f'the report of draft {number}, to reuse it')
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
            if segment_record(report, fmt, sc.beat) is None:
                raise EngineError(f'draft {number} has no record of the {fmt} segment for beat {sc.beat}; render it all')
    return prev, report


def segment_record(report, fmt, beat):
    for s in report.get('segments') or []:
        if s.get('format') == fmt and s.get('beat') == beat and isinstance(s.get('cues'), list):
            return s
    return None


def render(workspace, video, formats=None, look=None, jobs=None, only=None, source_draft=None, every=False):
    formats, look = wanted_outputs(workspace, video, formats, look, every)
    SB.check_formats(formats)
    if (only is None) != (source_draft is None):
        raise EngineError('--only and --from go together')
    ffmpeg = ffmpeg_path()
    began = time.time()
    summary = check(workspace, video, formats, look)    # a broken scene stops here, before any file is written
    ws, vdir = SB.video_dir(workspace, video)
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
    jobs = jobs or min(4, os.cpu_count() or 1)

    def fill(partial, n):
        for name in SOURCE_FILES:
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
        write_json(os.path.join(partial, 'report.json'), report)
        return report, len(done), len(reused)

    _, out, (report, rendered, copied) = build(parent, DRAFT, fill)
    rel = os.path.relpath(out, ws)
    return dict(folder=rel, films=[os.path.join(rel, f) for f in report['films']], seconds=timeline.seconds,
                wall_seconds=report['wall_seconds'], rendered=rendered, reused=copied, also_rendered=added,
                sound=False, brand_warnings=report['brand_warnings'], issues=report['issues'])


def sound_tools():
    try:
        from engine import sound
    except ImportError as e:
        raise MissingTool(f'sound packages are missing in this Python ({e}). See references/engine-guide.md')
    return sound


def sound_settings(vdir):
    """source/sound.json, all optional: {"music": "calm" or a theme clip, "energy": {"3": "low"},
    "effects": true, "place": [{"clip": "chime", "beat": 1, "at": 0, "gain_db": 0}], "brand_clips": true}."""
    path = os.path.join(vdir, 'source', 'sound.json')
    if not os.path.exists(path):
        return dict(music=None, energy={}, effects=True, place=[], brand_clips=True, line=None)
    try:
        with open(path, encoding='utf-8') as fh:
            data = json.load(fh)
        unknown = sorted(set(data) - {'music', 'energy', 'effects', 'place', 'brand_clips', 'line'})
        energy = {int(k): v for k, v in (data.get('energy') or {}).items()}
    except (OSError, ValueError, AttributeError, TypeError) as e:
        raise EngineError(f'source/sound.json is not usable: {e}')
    if not isinstance(data.get('music'), (str, type(None))):
        raise EngineError('source/sound.json "music" must be the name of a style')
    if unknown:
        raise EngineError(f'source/sound.json has unknown settings: {", ".join(unknown)}')
    for key in ('effects', 'brand_clips'):
        if not isinstance(data.get(key, True), bool):
            raise EngineError(f'source/sound.json "{key}" must be true or false')
    return dict(music=data.get('music'), energy=energy, effects=data.get('effects', True),
                place=placements(data.get('place', []), 'source/sound.json "place"'),
                brand_clips=data.get('brand_clips', True), line=spoken_line(data.get('line')))


def spoken_line(value):
    """sound.json "line": {"beat", "at", "text", "take": a "line" clip or null}."""
    if value is None:
        return None
    if (not isinstance(value, dict) or set(value) - {'beat', 'at', 'text', 'take'} or not isinstance(value.get('beat'), int)
            or not number(value.get('at', 0), 0, 600) or not isinstance(value.get('text'), str)
            or not 0 < len(value['text'].strip()) <= 400 or not isinstance(value.get('take'), (str, type(None)))):
        raise EngineError('source/sound.json "line" is {"beat", "at" (seconds), "text" (up to 400 characters), '
                          '"take" (a line clip, or null)}')
    return dict(beat=value['beat'], at=float(value.get('at', 0)), text=value['text'].strip(), take=value.get('take'))


def number(value, lo, hi):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and lo <= value <= hi


def placements(value, where):
    if not isinstance(value, list):
        raise EngineError(f'{where} must be a list')
    out = []
    for p in value:
        if (not isinstance(p, dict) or set(p) - {'clip', 'beat', 'at', 'gain_db'} or not isinstance(p.get('clip'), str)
                or not isinstance(p.get('beat'), int) or not number(p.get('at', 0), 0, 600)
                or not number(p.get('gain_db', 0), -30, 30)):
            raise EngineError(f'{where}: each entry is {{"clip", "beat", "at" (seconds), "gain_db" (-30 to 30)}}')
        out.append(dict(clip=p['clip'], beat=p['beat'], at=float(p.get('at', 0)), gain_db=float(p.get('gain_db', 0))))
    return out


def brand_sound(ws):
    """The brand's standing sound rules from brand.json "sound": which clip opens and closes a video, and how
    far placed clips sit over the music."""
    data = read_json(os.path.join(ws, 'config', 'brand.json'), 'config/brand.json')
    rules = data.get('sound') or {}
    if not isinstance(rules, dict) or set(rules) - set(SOUND_KEYS):
        raise EngineError('brand.json "sound" takes "opening", "closing", "clips_over_music_db" and "speaker"')
    over = rules.get('clips_over_music_db')
    over = 3.0 if over is None else over
    if not number(over, -20, 20) or any(not isinstance(rules.get(k), (str, type(None)))
                                        for k in ('opening', 'closing', 'speaker')):
        raise EngineError('brand.json "sound" has a value of the wrong kind')
    return dict(opening=rules.get('opening'), closing=rules.get('closing'), speaker=rules.get('speaker'), over=float(over))


def soundtrack(S, ws, timeline, settings, music):
    """The music (a built-in style or a theme clip) and the brand's clips on their beats."""
    from engine import audio
    found = audio.clips(ws)
    themes = [c for c, e in found.items() if e.get('role') == 'theme']
    if music in S.STYLES:
        bed, changes = S.music(timeline, music, settings['energy']), []
    elif music in themes:
        bed, changes = audio.bed(timeline, audio.read(ws, found, music), settings['energy'])
    else:
        raise EngineError(f'choose the music with --music or in source/sound.json: {", ".join(list(S.STYLES) + themes)}')
    rules = brand_sound(ws)
    wanted = list(settings['place'])
    if settings['brand_clips']:
        for key, scene in (('opening', timeline.scenes[0]), ('closing', timeline.scenes[-1])):
            if rules[key] and not any(p['clip'] == rules[key] and p['beat'] == scene.beat for p in wanted):
                wanted.append(dict(clip=rules[key], beat=scene.beat, at=0.0, gain_db=0.0))
    extra, placed = audio.place(timeline, ws, found, wanted, bed, rules['over'])
    used = sorted({p['clip'] for p in placed} | ({music} if music in themes else set()))
    return bed, extra, dict(balanced=changes, placed=placed,
                            clips=[dict(id=c, sha256=found[c]['sha256']) for c in used])


def add_line(S, ffmpeg, ws, timeline, line, level_db):
    """The spoken line on its own bus, levelled like a voice. Returns (bus, (start, end), report, issues)."""
    from engine import audio, line as spoken
    scene = next((s for s in timeline.scenes if s.beat == line['beat']), None)
    if scene is None:
        raise EngineError(f'the spoken line is on beat {line["beat"]}, which the timeline lacks')
    clips = []
    if line['take']:
        found = audio.clips(ws)
        x = audio.read(ws, found, line['take'])
        if found[line['take']].get('role') != 'line':
            raise EngineError(f'clip {line["take"]} is not a "line" clip')
        clips = [dict(id=line['take'], sha256=found[line['take']]['sha256'])]
    else:
        x = spoken.placeholder(ffmpeg, line['text'], brand_sound(ws)['speaker'])
    start = scene.start + line['at']
    bus = S.silence(timeline)
    own = audio.loud_db(x)
    try:
        audio.lay(bus, x, start, level_db - own if own is not None else 0.0)
    except S.SoundError as e:
        raise EngineError(f'the spoken line {e}')
    seconds = len(x) / S.SR
    issues = []
    over = start + seconds - (scene.start + scene.end_seconds)
    if over > 0.05:
        issues.append(f'the spoken line runs {over:.1f} s past beat {scene.beat}; lengthen it with retime --beat '
                      f'{scene.beat}={over + 0.3:.1f}, or shorten the line')
    report = dict(beat=scene.beat, at=line['at'], text=line['text'], take=line['take'], seconds=round(seconds, 2),
                  placeholder=not line['take'])
    return bus, (start, min(start + seconds, timeline.seconds)), report, issues, clips


def merged(spans):
    """Time spans with overlapping ones joined."""
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def cast_voices(S, ws, speakers):
    """Pitches for the speakers, assigned over every character in the workspace so a voice is the same in
    each video and in its sample. Warnings are those about these speakers."""
    everyone = sorted(set(C.names(ws)) | set(speakers))
    pitches, alike = S.voice_pitches({who: C.load(ws, who)['voice_pitch'] for who in everyone})
    return ({who: pitches[who] for who in speakers},
            [w for w in alike if all(name in speakers for name in w.split(' sound ')[0].split(' and '))])


def loudness(ffmpeg, path):
    p = subprocess.run([ffmpeg, '-nostdin', '-hide_banner', '-i', path, '-af', 'ebur128', '-f', 'null', '-'],
                       capture_output=True, text=True)
    found = re.findall(r'\bI:\s*(-?\d+(?:\.\d+)?) LUFS', p.stderr)
    return float(found[-1]) if p.returncode == 0 and found else None


def draft(workspace, video, number):
    ws, vdir = SB.video_dir(workspace, video)
    folder = os.path.join('renders', f'{DRAFT}{number}')
    path = os.path.join(vdir, folder, 'report.json')
    if not os.path.isfile(path):
        raise EngineError(f'there is no finished draft {number}')
    report = read_json(path, f'the report of draft {number}')
    return ws, vdir, folder, report


def music_options(workspace, video, number):
    """Each music style alone, as audio, so one can be chosen before it goes on picture."""
    ffmpeg = ffmpeg_path()
    S = sound_tools()
    if number is None:                      # before any draft, e.g. at the animation storyboard
        ws, vdir = SB.video_dir(workspace, video)
        folder, parent = 'source', os.path.join(vdir, 'audio')
    else:
        ws, vdir, folder, _ = draft(workspace, video, number)
        parent = os.path.join(vdir, folder)
    settings = sound_settings(vdir)
    timeline = Timeline.load(os.path.join(vdir, folder, 'timeline.json'))

    from engine import audio
    themes = [c for c, e in audio.clips(ws).items() if e.get('role') == 'theme']

    def fill(out, n):
        def option(name):
            bed, extra, _ = soundtrack(S, ws, timeline, settings, name)
            bed = bed + extra                       # each option is heard with the brand's clips
            bed = S.peak_to(bed, -3)
            wav = os.path.join(out, f'music-{name}.wav')
            S.save(wav, bed)
            m4a = os.path.join(out, f'music-{name}.m4a')
            encode_m4a(ffmpeg, wav, m4a, f'encode {name}')
            os.unlink(wav)
            about = S.STYLES[name]['about'] if name in S.STYLES else 'your own theme'
            return dict(music=name, about=about, file=f'music-{name}.m4a')

        with ThreadPoolExecutor() as pool:      # each style is independent
            return list(pool.map(option, themes + list(S.STYLES)))

    _, out, options = build(parent, 'music-options-v', fill)
    rel = os.path.relpath(out, ws)
    return dict(folder=rel, options=[dict(o, file=os.path.join(rel, o['file'])) for o in options])


def add_sound(workspace, video, number, music=None):
    """Mix sound for a finished draft and put it on a copy of each film. Picture is not re-encoded."""
    ffmpeg = ffmpeg_path()
    S = sound_tools()
    ws, vdir, folder, report = draft(workspace, video, number)
    settings = sound_settings(vdir)
    music = music or settings['music']
    timeline = Timeline.load(os.path.join(vdir, folder, 'timeline.json'))
    # cues recorded as each segment was drawn, so effects match the picture even where segments were reused
    # one mix serves every format, so it takes the arrivals of all of them
    cues = {}
    for sc in timeline.scenes:
        records = [segment_record(report, fmt, sc.beat) for fmt in report['formats']]
        if None in records:
            raise EngineError(f'draft {number} has no cue record for beat {sc.beat}; render a new draft')
        cues[sc.beat] = sorted({at for record in records for at in record['cues']})
    speakers = sorted({who for s in timeline.scenes for who in s.syllables})
    pitches, alike = cast_voices(S, ws, speakers)
    bed, extra, brand_audio = soundtrack(S, ws, timeline, settings, music)
    voice, spans = S.voices(timeline, pitches)
    fx, effect_count = S.effects(timeline, cues)
    if not settings['effects']:
        fx, effect_count = fx * 0, 0
    said, line_issues = None, []
    if settings['line']:
        # as loud as the beeps are when someone is talking, or a fixed level in a film without them
        level = S.rms(voice, spans) if spans else -18.0
        speech, span, said, line_issues, clips = add_line(S, ffmpeg, ws, timeline, settings['line'], level)
        voice = voice + speech
        if any(a < span[1] and b > span[0] for a, b in spans):
            line_issues.append(f'the spoken line plays over babble on beat {said["beat"]}; move it or that speech')
        spans = merged(spans + [span])
        brand_audio['clips'] += [c for c in clips if c['id'] not in {u['id'] for u in brand_audio['clips']}]
    total, measured = S.mix(bed, voice, fx, spans, extra=extra)
    parent = os.path.join(vdir, folder)

    def fill(out, n):
        wav = os.path.join(out, f'mix-{music}.wav')
        S.save(wav, total)
        encoded = os.path.join(out, 'mix.m4a')              # encoded once, copied onto every format
        encode_m4a(ffmpeg, wav, encoded, 'encode the mix')
        films = []
        for fmt in report['formats']:
            picture = os.path.join(parent, f'{video}-{fmt}.mp4')
            name = f'{video}-{fmt}-{music}.mp4'
            run_ffmpeg(ffmpeg, ['-i', picture, '-i', encoded, '-map', '0:v:0', '-map', '1:a:0', '-c', 'copy',
                                '-movflags', '+faststart', os.path.join(out, name)], f'add sound to the {fmt} film')
            films.append(name)
        os.unlink(encoded)
        measured['loudness_lufs'] = loudness(ffmpeg, wav)
        issues = list(alike) + line_issues
        if spans and not 10 <= measured['voice_over_music_db'] <= 16:
            issues.append(f'voices sit {measured["voice_over_music_db"]} dB over the music; aim for 10 to 16')
        if measured['loudness_lufs'] is None:
            issues.append('loudness could not be measured')
        elif not -22 <= measured['loudness_lufs'] <= -12:
            issues.append(f'loudness is {measured["loudness_lufs"]} LUFS, outside -22 to -12')
        result = dict(version=n, draft=number, music=music, energy=S.energies(timeline, settings['energy']),
                      voices=pitches, effects=effect_count, seconds=timeline.seconds, measured=measured,
                      films=films, issues=issues, heard=False, line=said, **brand_audio)
        write_json(os.path.join(out, 'report.json'), result)
        return result

    _, out, result = build(parent, 'sound-v', fill)
    rel = os.path.relpath(out, ws)
    return dict(result, folder=rel, films=[os.path.join(rel, f) for f in result['films']])


def voice_sample(workspace, character):
    """A character's babble in each mood, one after another, to hear the voice."""
    ffmpeg = ffmpeg_path()
    S = sound_tools()
    from engine import speech
    ws = SB.require_workspace(workspace)
    if character not in C.names(ws):
        raise EngineError(f'no character {character!r}')
    pitches, _ = cast_voices(S, ws, [character])
    _, alike = cast_voices(S, ws, C.names(ws))
    scenes = [dict(beat=i + 1, seconds=2.2, speech=[dict(who=character, at=0.2, seconds=1.6, mood=m)])
              for i, m in enumerate(speech.MOODS)]
    timeline = Timeline(dict(version=1, scenes=scenes))
    voice, _ = S.voices(timeline, pitches)
    voice = S.peak_to(voice, -3)
    parent = os.path.join(ws, 'config', 'characters', character)
    n = SB.next_version(parent, 'voice-v', '.m4a')
    out = os.path.join(parent, f'voice-v{n}.m4a')
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, 'voice.wav')
        S.save(wav, voice)
        encode_m4a(ffmpeg, wav, out, 'encode the voice sample')
    return dict(file=os.path.relpath(out, ws), moods=list(speech.MOODS), pitch=pitches[character],
                warnings=[w for w in alike if character in w.split(' sound ')[0].split(' and ')])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('init'); p.add_argument('workspace'); p.add_argument('video'); p.add_argument('--sketch', type=int); p.add_argument('--energy', choices=ENERGIES)
    for name in ('check', 'render'):
        p = sub.add_parser(name); p.add_argument('workspace'); p.add_argument('video')
        p.add_argument('--formats'); p.add_argument('--look')
    p.add_argument('--jobs', type=int); p.add_argument('--only'); p.add_argument('--from', dest='source', type=int)
    p.add_argument('--all', action='store_true')
    for name in ('music', 'sound'):
        q = sub.add_parser(name); q.add_argument('workspace'); q.add_argument('video')
        q.add_argument('--draft', type=int, required=name == 'sound')
    q.add_argument('--music')
    v = sub.add_parser('voice'); v.add_argument('workspace'); v.add_argument('character')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'init':
            out = init(a.workspace, a.video, a.sketch, a.energy)
        elif a.cmd == 'voice':
            out = voice_sample(a.workspace, a.character)
        elif a.cmd == 'music':
            out = music_options(a.workspace, a.video, a.draft)
        elif a.cmd == 'sound':
            out = add_sound(a.workspace, a.video, a.draft, a.music)
        else:
            formats = None if a.formats is None else [x.strip() for x in a.formats.split(',') if x.strip()]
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
                out = render(a.workspace, a.video, formats, a.look, a.jobs, only, a.source, a.all)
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
