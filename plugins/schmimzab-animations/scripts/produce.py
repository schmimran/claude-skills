#!/usr/bin/env python3
"""The steps around a render: stills to approve, look options, review packs, retiming, releases and variants.

    produce.py stills  <workspace> <video> [--formats ...] [--look NAME]   settled stills from the real scene code
    produce.py options <workspace> <character> --file options.json         labelled versions of one character
    produce.py review  <workspace> <video> --draft N [--sound M]           stills pulled from the film, checks, changes
    produce.py retime  <workspace> <video> [--scale F] [--beat N=SECONDS]  change timing; the old timeline is kept
    produce.py release <workspace> <video> --draft N (--sound M | --silent) [--accept-issues]
    produce.py variant <workspace> <video> --release N --height PIXELS     smaller copies of a release

Every run writes a new numbered folder or file and never overwrites an earlier one.
Exit code 2 is a refusal; 3 means the drawing packages or ffmpeg are missing. See references/production-guide.md.
"""
import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import animate as A                                  # noqa: E402  (exits 3 when the packages are missing)
import storyboard as SB                              # noqa: E402
import skia                                          # noqa: E402
from engine import characters as C                   # noqa: E402
from engine import draw as D                         # noqa: E402
from engine.brand import Brand                       # noqa: E402
from engine.draw import EngineError                  # noqa: E402
from engine.timeline import Timeline, TimelineError  # noqa: E402


def ffmpeg_path():
    found = shutil.which('ffmpeg')
    if not found:
        raise A.MissingTool('ffmpeg is not on PATH')
    return found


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


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for block in iter(lambda: fh.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def build(parent, prefix, fill):
    """Make parent/<prefix>N through a .partial folder, so a failed run leaves nothing behind."""
    n, out = A.new_folder(parent, prefix)
    partial = out + '.partial'
    try:
        result = fill(partial, n)
        os.rename(partial, out)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)     # only the folder this run made
        raise
    return n, out, result


# ------------------------------------------------------------------ stills and options
def stills(workspace, video, formats=('landscape', 'portrait'), look=None):
    A.check_formats(formats)
    ws, vdir = A.video_dir(workspace, video)
    brand = Brand.load(ws, look)
    drawn, issues, timeline = {}, [], None
    for fmt in formats:
        film = A.load(vdir, brand, fmt)
        timeline = film.timeline
        for i, sc in enumerate(timeline.scenes):
            last = sc.frames - 1
            stage = A.guarded(film, i, last, lambda: film.scene(i, last / timeline.fps))
            stage.draw_captions(stage.c, 1.0)
            drawn[fmt, i] = stage.surface.makeImageSnapshot()
            issues += [dict(beat=sc.beat, format=fmt, issue=m) for m in stage.issues]

    def fill(folder, n):
        sheets = []
        for fmt in formats:
            images, labels = [], []
            for i, sc in enumerate(timeline.scenes):
                drawn[fmt, i].save(os.path.join(folder, f'beat-{sc.beat:02d}-{fmt}.png'), skia.kPNG)
                images.append(drawn[fmt, i])
                labels.append(f'{sc.beat}  {sc.start:g}-{sc.start + sc.end_seconds:g} s  {sc.transition}')
            SB.sheet(images, labels, fmt, os.path.join(folder, f'sheet-{fmt}.png'))
            sheets.append(f'sheet-{fmt}.png')
        for name in ('scenes.py', 'timeline.json'):
            shutil.copyfile(os.path.join(vdir, 'source', name), os.path.join(folder, name))
        write_json(os.path.join(folder, 'report.json'), dict(version=n, look=look, formats=list(formats),
                   seconds=timeline.seconds, issues=issues, brand_warnings=brand.warnings))
        return sheets

    _, out, sheets = build(os.path.join(vdir, 'animatic'), 'stills-v', fill)
    rel = os.path.relpath(out, ws)
    return dict(folder=rel, sheets=[os.path.join(rel, s) for s in sheets], issues=issues, brand_warnings=brand.warnings)


def options(workspace, character, path, look=None):
    """One sheet showing a character with each set of changes, labelled, in two moods."""
    ws = SB.require_workspace(workspace)
    brand = Brand.load(ws, look)
    base_path = os.path.join(ws, 'config', 'characters', character, 'character.json')
    C.load(ws, character)                                       # refuses a bad name or file
    base = read_json(base_path, 'the character')
    wanted = read_json(path, 'the options file')
    if not isinstance(wanted, list) or not 2 <= len(wanted) <= 6:
        raise EngineError('the options file must be a list of 2 to 6 options')
    specs = []
    for o in wanted:
        if not isinstance(o, dict) or not isinstance(o.get('label'), str) or not isinstance(o.get('settings'), dict):
            raise EngineError('each option needs a "label" and "settings" (the character settings to change)')
        merged = dict(base)
        for key, value in o['settings'].items():
            if isinstance(value, dict) and isinstance(merged.get(key), dict):
                value = dict(merged[key], **value)
            merged[key] = value
        specs.append((o['label'], C.merge(merged), merged))
    cw, h = 440, 900
    surface = skia.Surface(cw * len(specs), h)
    c = surface.getCanvas()
    c.clear(D.color(brand.roles['wall']))
    f = skia.Font(skia.Typeface.MakeFromName('Helvetica', skia.FontStyle.Bold()), 28)
    for i, (label, spec, _) in enumerate(specs):
        x = i * cw + cw / 2
        C.draw(c, spec, x, 460, 0.7, mood='neutral')
        C.draw(c, spec, x, 840, 0.55, mood='happy', arms='wave', talk=0.6)
        c.save()
        c.clipRect(skia.Rect.MakeXYWH(i * cw + 10, 0, cw - 20, 60))
        c.drawString(label, i * cw + 20, 42, f, D.fill(brand.roles['ink']))
        c.restore()
    parent = os.path.join(ws, 'config', 'assets', 'reference')
    prefix = f'options-{character}-v'
    n = SB.next_version(parent, prefix, '.png')
    out = os.path.join(parent, f'{prefix}{n}.png')
    write_json(os.path.join(parent, f'{prefix}{n}.json'), [dict(label=l, character=m) for l, _, m in specs])
    surface.makeImageSnapshot().save(out, skia.kPNG)
    return dict(sheet=os.path.relpath(out, ws), settings=os.path.relpath(out[:-4] + '.json', ws),
                options=[l for l, _, _ in specs])


# ------------------------------------------------------------------ review
def timeline_changes(before, after):
    """What differs between two timelines, in plain words."""
    old = {s.beat: s for s in before.scenes}
    new = {s.beat: s for s in after.scenes}
    out = [f'beat {b} added' for b in new if b not in old] + [f'beat {b} removed' for b in old if b not in new]
    if [b for b in old if b in new] != [b for b in new if b in old]:
        out.append('beats are in a different order')
    for beat in (b for b in new if b in old):
        a, b = old[beat], new[beat]
        if a.frames != b.frames:
            out.append(f'beat {beat}: length {a.end_seconds:g} s to {b.end_seconds:g} s')
        if (a.transition, a.transition_frames) != (b.transition, b.transition_frames):
            out.append(f'beat {beat}: transition {a.transition} to {b.transition} ({b.transition_seconds:g} s)')
        if (a.caption_in, a.caption_out) != (b.caption_in, b.caption_out) and a.frames == b.frames:
            out.append(f'beat {beat}: caption timing changed')
        if a.speech != b.speech:
            out.append(f'beat {beat}: speech changed')
    if before.seconds != after.seconds:
        out.append(f'film length {before.seconds:g} s to {after.seconds:g} s')
    return out


def sound_report(vdir, folder, number):
    report = read_json(os.path.join(vdir, folder, f'sound-v{number}', 'report.json'), f'sound version {number}')
    return os.path.join(folder, f'sound-v{number}'), report


def review(workspace, video, draft, sound=None):
    ffmpeg = ffmpeg_path()
    ws, vdir, folder, report = A.draft(workspace, video, draft)
    timeline = Timeline.load(os.path.join(vdir, folder, 'timeline.json'))
    snd = None
    if sound is not None:
        sound_folder, snd = sound_report(vdir, folder, sound)
    films = {fmt: os.path.join(vdir, folder, f'{video}-{fmt}.mp4') for fmt in report['formats']}
    previous, changes = None, []
    for n in range(draft - 1, 0, -1):
        old = os.path.join(vdir, 'renders', f'{A.DRAFT}{n}')
        if os.path.isfile(os.path.join(old, 'report.json')):
            previous = n
            changes = timeline_changes(Timeline.load(os.path.join(old, 'timeline.json')), timeline)
            if sha256(os.path.join(old, 'scenes.py')) != sha256(os.path.join(vdir, folder, 'scenes.py')):
                changes.append('the scene file changed')
            break
    # a frame just after each transition begins, and one late in each scene where everything has arrived
    moments = []
    for sc in timeline.scenes:
        if sc.transition_frames:
            moments.append((sc.start_frame + sc.transition_frames // 2, f'{sc.beat} into'))
        moments.append((sc.start_frame + int(sc.frames * 0.85), f'{sc.beat}'))

    def fill(out, n):
        sheets = []
        for fmt, film in films.items():
            tmp = os.path.join(out, f'frames-{fmt}')
            os.makedirs(tmp)
            pick = '+'.join(f'eq(n\\,{frame})' for frame, _ in moments)
            p = subprocess.run([ffmpeg, '-nostdin', '-n', '-loglevel', 'error', '-i', film, '-vf', f"select='{pick}'",
                                '-fps_mode', 'passthrough', os.path.join(tmp, '%04d.png')], capture_output=True, text=True)
            got = sorted(os.listdir(tmp))
            if p.returncode or len(got) != len(moments):
                raise EngineError(f'could not pull check frames from the {fmt} film: {p.stderr[-400:]}')
            images = [skia.Image.open(os.path.join(tmp, g)) for g in got]
            SB.sheet(images, [label for _, label in moments], fmt, os.path.join(out, f'sheet-{fmt}.png'))
            del images
            shutil.rmtree(tmp)
            sheets.append(f'sheet-{fmt}.png')
        lines = [f'# Review of draft {draft}' + (f', sound {sound}' if sound else ', silent'), '',
                 f'{timeline.seconds:g} s, {", ".join(report["formats"])}.', '', '## Changed since draft '
                 + (str(previous) if previous else '(none earlier)')]
        lines += [f'- {c}' for c in changes] or ['- nothing found in the timeline or scene file' if previous else '- first draft']
        lines += ['', '## Picture checks']
        lines += [f'- beat {i["beat"]} ({i["format"]}): {i["issue"]}' for i in report['issues']] or ['- no issue reported']
        lines += ['', '## Sound checks']
        if snd:
            m = snd['measured']
            lines.append(f'- music {snd["music"]}; peak {m["peak_dbfs"]} dBFS; loudness {m["loudness_lufs"]} LUFS; '
                         f'voices over music {m["voice_over_music_db"]} dB')
            lines += [f'- {i}' for i in snd['issues']]
        else:
            lines.append('- no sound in this review')
        lines += ['', '## Not checked', '- Nobody making this has watched it play or heard it.',
                  '- Frames show single moments; pace and movement need a person.', '']
        with open(os.path.join(out, 'review.md'), 'x', encoding='utf-8') as fh:
            fh.write('\n'.join(lines))
        return sheets

    _, out, sheets = build(os.path.join(vdir, folder), 'review-v', fill)
    rel = os.path.relpath(out, ws)
    return dict(folder=rel, review=os.path.join(rel, 'review.md'), sheets=[os.path.join(rel, s) for s in sheets],
                compared_with=previous, changes=changes, issues=report['issues'] + (
                    [dict(beat=None, format='sound', issue=i) for i in snd['issues']] if snd else []))


# ------------------------------------------------------------------ retime
def retime(workspace, video, scale=None, beats=None):
    ws, vdir = A.video_dir(workspace, video)
    path = os.path.join(vdir, 'source', 'timeline.json')
    data = read_json(path, 'the timeline')
    before = Timeline(data)
    beats = beats or {}
    if scale is None and not beats:
        raise EngineError('give --scale, --beat, or both')
    if scale is not None and not (math.isfinite(scale) and 0.5 <= scale <= 2):
        raise EngineError('--scale must be from 0.5 to 2')
    unknown = sorted(set(beats) - {s.beat for s in before.scenes})
    if unknown:
        raise EngineError(f'no such beat: {", ".join(map(str, unknown))}')
    for e in data['scenes']:
        if scale is not None:
            e['seconds'] = round(e['seconds'] * scale, 3)
            for key in ('in', 'out'):
                if key in (e.get('caption') or {}):
                    e['caption'][key] = round(e['caption'][key] * scale, 3)
            for said in e.get('speech') or []:
                said['at'], said['seconds'] = round(said['at'] * scale, 3), round(said['seconds'] * scale, 3)
        if e['beat'] in beats:
            e['seconds'] = round(e['seconds'] + beats[e['beat']], 3)
    after = Timeline(data)                   # refuses speech or captions that no longer fit, before writing
    history = os.path.join(vdir, 'source', 'history')
    n = SB.next_version(history, 'timeline-v', '.json')
    kept = os.path.join(history, f'timeline-v{n}.json')
    shutil.copyfile(path, kept)
    temp = path + '.new'
    with open(temp, 'x', encoding='utf-8') as fh:
        fh.write('{\n  "version": 1,\n  "fps": %d,\n  "scenes": [\n    ' % after.fps)
        fh.write(',\n    '.join(json.dumps(e, ensure_ascii=False) for e in data['scenes']))
        fh.write('\n  ]\n}\n')
    os.replace(temp, path)
    return dict(kept=os.path.relpath(kept, ws), seconds=after.seconds, changes=timeline_changes(before, after),
                note='Times inside scenes.py (appear, gesture, move) are not changed. Run animate.py check, then render.')


# ------------------------------------------------------------------ release and variants
def release(workspace, video, draft, sound=None, silent=False, accept=False):
    ws, vdir, folder, report = A.draft(workspace, video, draft)
    if (sound is None) == (not silent):
        raise EngineError('give --sound M, or --silent for a release without sound')
    problems = [f'beat {i["beat"]} ({i["format"]}): {i["issue"]}' for i in report['issues']]
    source, names, snd = folder, list(report['films']), None
    if sound is not None:
        source, snd = sound_report(vdir, folder, sound)
        names = list(snd['films'])
        problems += [f'sound: {i}' for i in snd['issues']]
    for name in ('scenes.py', 'timeline.json'):
        current = os.path.join(vdir, 'source', name)
        if not os.path.isfile(current) or sha256(current) != sha256(os.path.join(vdir, folder, name)):
            problems.append(f'source/{name} has changed since draft {draft}')
    if problems and not accept:
        raise EngineError('not released; resolve these or pass --accept-issues once the owner has:\n- '
                          + '\n- '.join(problems))
    for name in names:
        if os.path.basename(name) != name or not os.path.isfile(os.path.join(vdir, source, name)):
            raise EngineError(f'the film {name} is missing')

    def fill(out, n):
        files = []
        for name in names:
            shutil.copyfile(os.path.join(vdir, source, name), os.path.join(out, name))
            files.append(dict(file=name, bytes=os.path.getsize(os.path.join(out, name)), sha256=sha256(os.path.join(out, name))))
        write_json(os.path.join(out, 'manifest.json'), dict(
            release=n, video=video, draft=draft, sound=sound, music=snd['music'] if snd else None,
            seconds=report['seconds'], files=files, accepted_issues=problems))
        return files

    n, out, files = build(os.path.join(vdir, 'final'), 'release-v', fill)
    rel = os.path.relpath(out, ws)
    return dict(folder=rel, release=n, files=[os.path.join(rel, f['file']) for f in files], accepted_issues=problems)


def variant(workspace, video, number, height):
    """Smaller copies of a release's films. height is the short edge: 720 gives 1280x720 or 720x1280."""
    ffmpeg = ffmpeg_path()
    ws, vdir = A.video_dir(workspace, video)
    source = os.path.join(vdir, 'final', f'release-v{number}')
    manifest = read_json(os.path.join(source, 'manifest.json'), f'release {number}')
    if height not in (360, 480, 540, 720):
        raise EngineError('--height must be 360, 480, 540 or 720; larger sizes need a render, not a copy')

    def fill(out, n):
        files = []
        for f in manifest['files']:
            name = os.path.basename(f['file'])
            original = os.path.join(source, name)
            if not os.path.isfile(original) or sha256(original) != f['sha256']:
                raise EngineError(f'{name} no longer matches the release manifest')
            made = f'{name[:-4]}-{height}p.mp4'
            scale = f"scale='if(gt(iw,ih),-2,{height})':'if(gt(iw,ih),{height},-2)'"
            p = subprocess.run([ffmpeg, '-nostdin', '-n', '-loglevel', 'error', '-i', original, '-vf', scale,
                                '-c:v', 'libx264', '-crf', '19', '-preset', 'medium', '-pix_fmt', 'yuv420p',
                                '-c:a', 'copy', '-movflags', '+faststart', os.path.join(out, made)],
                               capture_output=True, text=True)
            if p.returncode:
                raise EngineError(f'ffmpeg could not resize {name}: {p.stderr[-400:]}')
            files.append(dict(file=made, sha256=sha256(os.path.join(out, made))))
        write_json(os.path.join(out, 'manifest.json'), dict(variant=n, release=number, height=height, files=files))
        return files

    _, out, files = build(os.path.join(vdir, 'variants'), 'set-v', fill)
    rel = os.path.relpath(out, ws)
    return dict(folder=rel, files=[os.path.join(rel, f['file']) for f in files])


def parse_beats(values):
    out = {}
    for v in values or []:
        try:
            beat, seconds = v.split('=')
            beat, seconds = int(beat), float(seconds)
        except ValueError:
            raise EngineError('--beat takes N=SECONDS, e.g. --beat 4=1.5 or --beat 4=-1')
        if not math.isfinite(seconds) or beat in out:
            raise EngineError('--beat needs one finite number of seconds per beat')
        out[beat] = seconds
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)

    def command(name, second='video'):
        p = sub.add_parser(name)
        p.add_argument('workspace')
        p.add_argument(second)
        return p

    p = command('stills'); p.add_argument('--formats', default='landscape,portrait'); p.add_argument('--look')
    p = command('options', 'character'); p.add_argument('--file', required=True); p.add_argument('--look')
    p = command('review'); p.add_argument('--draft', type=int, required=True); p.add_argument('--sound', type=int)
    p = command('retime'); p.add_argument('--scale', type=float); p.add_argument('--beat', action='append')
    p = command('release'); p.add_argument('--draft', type=int, required=True); p.add_argument('--sound', type=int)
    p.add_argument('--silent', action='store_true'); p.add_argument('--accept-issues', action='store_true')
    p = command('variant'); p.add_argument('--release', type=int, required=True); p.add_argument('--height', type=int, required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'stills':
            out = stills(a.workspace, a.video, [x.strip() for x in a.formats.split(',') if x.strip()], a.look)
        elif a.cmd == 'options':
            out = options(a.workspace, a.character, a.file, a.look)
        elif a.cmd == 'review':
            out = review(a.workspace, a.video, a.draft, a.sound)
        elif a.cmd == 'retime':
            out = retime(a.workspace, a.video, a.scale, parse_beats(a.beat))
        elif a.cmd == 'release':
            out = release(a.workspace, a.video, a.draft, a.sound, a.silent, a.accept_issues)
        else:
            out = variant(a.workspace, a.video, a.release, a.height)
    except A.MissingTool as e:
        print(json.dumps(dict(error=str(e))), file=sys.stderr)
        return 3
    except (EngineError, TimelineError) as e:
        print(json.dumps(dict(error=str(e)), ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
