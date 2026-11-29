#!/usr/bin/env python3
"""The steps around a render: stills to approve, look options, review packs, retiming, releases and variants.

    produce.py stills  <workspace> <video> [--formats ...] [--look NAME]   settled stills from the real scene code
    produce.py options <workspace> <character> --file options.json         labelled versions of one character
    produce.py sheet   <workspace> <character>                             every mood and pose, for approval
    produce.py review  <workspace> <video> --draft N [--sound M]           stills pulled from the film, checks, changes
    produce.py retime  <workspace> <video> [--scale F] [--beat N=SECONDS]  change timing; the old timeline is kept
    produce.py release <workspace> <video> --draft N (--sound M | --silent) [--also DRAFT:SOUND]... [--accept-issues]
    produce.py variant <workspace> <video> --release N --height PIXELS     smaller copies of a release

Every run writes a new numbered folder or file and never overwrites an earlier one.
Exit code 2 is a refusal; 3 means the drawing packages or ffmpeg are missing. See references/production-guide.md.
"""
import argparse
import contextlib
import json
import math
import os
import shutil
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
from engine import timeline as TL                  # noqa: E402
from engine.timeline import Timeline, TimelineError  # noqa: E402
from workspace import HEIGHTS, SHAPES, SLUG_RE, sha256_of as sha256   # noqa: E402

read_json, write_json, build = A.read_json, A.write_json, A.build


# ------------------------------------------------------------------ stills and options
def stills(workspace, video, formats=None, look=None):
    formats, look = A.wanted_outputs(workspace, video, formats, look, every=True)
    SB.check_formats(formats)
    ws, vdir = SB.video_dir(workspace, video)
    brand = Brand.load(ws, look)
    drawn, issues, timeline = {}, [], None
    for fmt in formats:
        film = A.load(vdir, brand, fmt)
        timeline = film.timeline
        for i, sc in enumerate(timeline.scenes):
            stage = film.settled(i)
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
        for name in A.SOURCE_FILES:
            shutil.copyfile(os.path.join(vdir, 'source', name), os.path.join(folder, name))
        write_json(os.path.join(folder, 'report.json'), dict(version=n, look=look, formats=list(formats),
                   seconds=timeline.seconds, issues=issues, brand_warnings=brand.warnings))
        return sheets

    _, out, sheets = build(os.path.join(vdir, 'animatic'), 'stills-v', fill)
    rel = os.path.relpath(out, ws)
    return dict(folder=rel, sheets=[os.path.join(rel, s) for s in sheets], issues=issues, brand_warnings=brand.warnings)


@contextlib.contextmanager
def refusing(label):
    """A setting of the wrong kind is a refusal that names the option, not a crash."""
    try:
        yield
    except (TypeError, ValueError, KeyError, AttributeError, IndexError) as e:
        raise EngineError(f'option "{label}" has a setting of the wrong kind: {type(e).__name__}: {e}')


def options(workspace, character, path, look=None):
    """One sheet showing a character with each set of changes, labelled, in two moods."""
    ws = SB.require_workspace(workspace)
    brand = Brand.load(ws, look)
    base_path = os.path.join(ws, 'config', 'characters', character, 'character.json')
    C.folder(ws, character)                                     # refuses a bad name
    base = {}                                                   # a character that does not exist yet
    if os.path.exists(base_path):
        C.load(ws, character)                                   # refuses a bad file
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
        with refusing(o['label']):
            specs.append((o['label'], C.merge(merged), merged))
    cw, h = 440, 900
    surface = skia.Surface(cw * len(specs), h)
    c = surface.getCanvas()
    c.clear(D.color(brand.roles['wall']))
    f = skia.Font(skia.Typeface.MakeFromName('Helvetica', skia.FontStyle.Bold()), 28)
    for i, (label, spec, _) in enumerate(specs):
        x = i * cw + cw / 2
        with refusing(label):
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


def sheet(workspace, character, look=None):
    """One character in every mood and a spread of poses, for approval."""
    ws = SB.require_workspace(workspace)
    brand = Brand.load(ws, look)
    spec = C.load(ws, character)
    cells = ([(m, dict(mood=m)) for m in C.MOODS] + [(a, dict(arms=a)) for a in C.ARMS]
             + [('turned', dict(turn=0.8, gaze=1)), ('leaning', dict(lean=6, mood='happy')), ('talking', dict(talk=0.8))])
    cols, cw, rh = 6, 400, 500
    rows = (len(cells) + cols - 1) // cols
    surface = skia.Surface(cols * cw, rows * rh)
    c = surface.getCanvas()
    c.clear(D.color(brand.roles['wall']))
    f = skia.Font(skia.Typeface.MakeFromName('Helvetica', skia.FontStyle.Bold()), 24)
    for i, (label, pose) in enumerate(cells):
        x, y = (i % cols) * cw, (i // cols) * rh
        C.draw(c, spec, x + cw / 2, y + rh - 30, 0.65, **pose)
        c.drawString(label, x + 16, y + 32, f, D.fill(brand.roles['ink']))
    parent = os.path.join(ws, 'config', 'characters', character)
    n = SB.next_version(parent, 'sheet-v', '.png')
    out = os.path.join(parent, f'sheet-v{n}.png')
    surface.makeImageSnapshot().save(out, skia.kPNG)
    return dict(sheet=os.path.relpath(out, ws))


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
        if a.speech != b.speech or a.moods != b.moods:
            out.append(f'beat {beat}: speech changed')
        if a.energy != b.energy:
            out.append(f'beat {beat}: energy {a.energy or "unset"} to {b.energy or "unset"}')
        if a.pause != b.pause:
            said = lambda p: f'{p[1]:g} s at {p[0]:g} s, music {p[2]}' if p else 'none'
            out.append(f'beat {beat}: pause {said(a.pause)} to {said(b.pause)}')
        if a.camera != b.camera:
            out.append(f'beat {beat}: camera changed')
        if a.style != b.style:
            out.append(f'beat {beat}: transition look changed')
        if a.rate != b.rate:
            out.append(f'beat {beat}: movement rate {a.rate:g} to {b.rate:g}')
    if before.seconds != after.seconds:
        out.append(f'film length {before.seconds:g} s to {after.seconds:g} s')
    return out


def sound_report(vdir, folder, number):
    report = read_json(os.path.join(vdir, folder, f'sound-v{number}', 'report.json'), f'sound version {number}')
    return os.path.join(folder, f'sound-v{number}'), report


def review(workspace, video, draft, sound=None):
    ffmpeg = A.ffmpeg_path()
    ws, vdir, folder, report = A.draft(workspace, video, draft)
    timeline = Timeline.load(os.path.join(vdir, folder, 'timeline.json'))
    snd = None
    if sound is not None:
        _, snd = sound_report(vdir, folder, sound)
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
            A.run_ffmpeg(ffmpeg, ['-i', film, '-vf', f"select='{pick}'", '-fps_mode', 'passthrough',
                                  os.path.join(tmp, '%04d.png')], f'pull check frames from the {fmt} film')
            got = sorted(os.listdir(tmp))
            if len(got) != len(moments):
                raise EngineError(f'could not pull every check frame from the {fmt} film')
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
            if snd.get('line'):
                said = snd['line']
                lines.append(f'- spoken line on beat {said["beat"]}: ' + ('MAC PLACEHOLDER VOICE, not releasable'
                             if said['placeholder'] else f'recording {said["take"]}') + f', {said["seconds"]} s')
            lines += [f'- clip {p["clip"]} on beat {p["beat"]} at {p["at"]:g} s, {p["gain_db"]:+g} dB'
                      + (', cut short by the end of the film' if p['cut_short'] else '') for p in snd.get('placed', [])]
            lines += [f'- theme level on beat {c["beat"]} changed {c["gain_db"]:+g} dB' for c in snd.get('balanced', [])]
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
    ws, vdir = SB.video_dir(workspace, video)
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
    TL.retime(data, scale, beats)
    after = Timeline(data)                   # refuses speech or captions that no longer fit, before writing
    history = os.path.join(vdir, 'source', 'history')
    n = SB.next_version(history, 'timeline-v', '.json')
    kept = os.path.join(history, f'timeline-v{n}.json')
    shutil.copyfile(path, kept)
    temp = path + '.new'
    with open(temp, 'x', encoding='utf-8') as fh:
        fh.write(TL.dumps(data))
    os.replace(temp, path)
    return dict(kept=os.path.relpath(kept, ws), seconds=after.seconds, changes=timeline_changes(before, after),
                note='--scale also changes how fast movement in scenes.py plays; --beat only adds or removes time. '
                     'Run animate.py check, then render.')


# ------------------------------------------------------------------ release and variants
def draft_films(workspace, video, draft, sound):
    """One draft's contribution to a release: its films (with sound unless `sound` is None) and open problems."""
    ws, vdir, folder, report = A.draft(workspace, video, draft)
    tag = f'draft {draft}: '
    problems = [f'{tag}beat {i["beat"]} ({i["format"]}): {i["issue"]}' for i in report['issues']]
    source, names, snd = folder, list(report['films']), None
    if sound is not None:
        source, snd = sound_report(vdir, folder, sound)
        names = list(snd['films'])
        problems += [f'{tag}sound: {i}' for i in snd['issues']]
        for c in snd.get('clips', []):
            from engine import audio                        # needs numpy, which a mixed sound already had
            path = audio.clip_path(ws, os.path.basename(c['id']))
            if not os.path.isfile(path) or sha256(path) != c['sha256']:
                problems.append(f'{tag}audio clip {c["id"]} has changed or gone since the sound was mixed')
    for name in A.SOURCE_FILES:
        current = os.path.join(vdir, 'source', name)
        if not os.path.isfile(current) or sha256(current) != sha256(os.path.join(vdir, folder, name)):
            problems.append(f'source/{name} has changed since draft {draft}')
    picture = {fmt: os.path.join(vdir, folder, f'{video}-{fmt}.mp4') for fmt in report['formats']}
    heard = {fmt: os.path.join(vdir, source, name) for fmt, name in zip(report['formats'], names)}
    said = (snd or {}).get('line')
    blocked = [f'{tag}the spoken line is still the Mac placeholder voice, which cannot be released; record the line, '
               'add it as a "line" clip and mix again'] if said and said.get('placeholder') else []
    return dict(blocked=blocked, draft=draft, sound=sound, music=snd['music'] if snd else None, look=report.get('look'),
                seconds=report['seconds'], names=names, heard=heard, picture=picture, problems=problems)


def check_variant(v):
    """A variant record as `set-outputs` writes it, or a refusal."""
    if not (isinstance(v, dict) and isinstance(v.get('id'), str) and SLUG_RE.match(v['id'])
            and v.get('format') in SHAPES and isinstance(v.get('look'), (str, type(None)))
            and isinstance(v.get('silent', False), bool)
            and (v.get('height') is None or good_height(v['height']))):
        raise EngineError('state.json holds a variant that set-outputs would not write; record the outputs again')


def good_height(height):
    return type(height) is int and height in HEIGHTS


def release(workspace, video, draft, sound=None, silent=False, accept=False, also=()):
    """Copy the main draft's films into a release, with any other drafts named in `also` as
    "DRAFT:SOUND" or "DRAFT:silent", and make the variants recorded for the video."""
    ws, vdir = SB.video_dir(workspace, video)
    if (sound is None) == (not silent):
        raise EngineError('give --sound M, or --silent for a release without sound')
    parts = [draft_films(ws, video, draft, sound)]
    for item in also:
        number, _, with_sound = item.partition(':')
        if not number.isdigit() or not (with_sound == 'silent' or with_sound.isdigit()):
            raise EngineError('--also takes DRAFT:SOUND or DRAFT:silent, like 3:1')
        parts.append(draft_films(ws, video, int(number), None if with_sound == 'silent' else int(with_sound)))
    problems = [p for part in parts for p in part['problems']]
    blocked = [p for part in parts for p in part['blocked']]
    if blocked:                                         # --accept-issues does not reach these
        raise EngineError('not released:\n- ' + '\n- '.join(blocked))
    main, variants = A.outputs(vdir)
    for v in variants:
        check_variant(v)                    # state.json may come from elsewhere; never bypassed
    plain, made, taken = [], [], set()
    for part in parts:
        for fmt, name in zip(part['heard'], part['names']):
            if name in taken:                                   # the same shape from a draft with another look
                name = f'{name[:-4]}-draft{part["draft"]}.mp4'
            taken.add(name)
            plain.append((name, part['heard'][fmt]))
    if main and not any(main['format'] in p['heard'] and p['look'] == main.get('look') for p in parts):
        problems.append(f'the main version ({main["format"]}) is not in these drafts')
    for v in variants:
        part = next((p for p in parts if v['format'] in p['heard'] and p['look'] == v.get('look')), None)
        if part is None:
            look = f', look {v["look"]}' if v.get('look') else ''
            problems.append(f'variant {v["id"]} is not covered: render {v["format"]}{look} and include that draft')
        elif v.get('height') or v.get('silent'):
            origin = part['picture' if v.get('silent') else 'heard'][v['format']]
            made.append((f'{video}-{v["id"]}.mp4', origin, v))
    if problems and not accept:
        raise EngineError('not released; resolve these or pass --accept-issues once the owner has:\n- '
                          + '\n- '.join(problems))
    for name, path in plain + [(n, p) for n, p, _ in made]:
        if os.path.basename(name) != name or not os.path.isfile(path):
            raise EngineError(f'the film {name} is missing')
    ffmpeg = A.ffmpeg_path() if any(v.get('height') for _, _, v in made) else None

    def fill(out, n):
        files = []

        def listed(name, variant=None, height=None):
            path = os.path.join(out, name)
            files.append(dict(file=name, bytes=os.path.getsize(path), sha256=sha256(path), variant=variant,
                              height=height))

        for name, path in plain:
            shutil.copyfile(path, os.path.join(out, name))
            listed(name)
        for name, path, v in made:
            if v.get('height'):
                resize(ffmpeg, path, os.path.join(out, name), v['height'])
            else:
                shutil.copyfile(path, os.path.join(out, name))
            listed(name, v['id'], v.get('height'))
        write_json(os.path.join(out, 'manifest.json'), dict(
            release=n, video=video, draft=draft, sound=sound, music=parts[0]['music'],
            drafts=[dict(draft=p['draft'], sound=p['sound']) for p in parts], main=main, variants=variants,
            seconds=parts[0]['seconds'], files=files, accepted_issues=problems))
        return files

    n, out, files = build(os.path.join(vdir, 'final'), 'release-v', fill)
    rel = os.path.relpath(out, ws)
    return dict(folder=rel, release=n, files=[os.path.join(rel, f['file']) for f in files], accepted_issues=problems)


def resize(ffmpeg, source, target, height):
    """A copy whose short edge is `height` pixels."""
    if not good_height(height):             # it goes into ffmpeg's filter text
        raise EngineError(f'a height must be one of {", ".join(map(str, HEIGHTS))}')
    scale = f"scale='if(gt(iw,ih),-2,{height})':'if(gt(iw,ih),{height},-2)'"
    A.run_ffmpeg(ffmpeg, ['-i', source, '-vf', scale, '-c:v', 'libx264', '-crf', '19', '-preset', 'medium',
                          '-pix_fmt', 'yuv420p', '-c:a', 'copy', '-movflags', '+faststart', target],
                 f'resize {os.path.basename(source)}')


def variant(workspace, video, number, height):
    """Smaller copies of a release's films. height is the short edge: 720 gives 1280x720 or 720x1280."""
    ffmpeg = A.ffmpeg_path()
    ws, vdir = SB.video_dir(workspace, video)
    source = os.path.join(vdir, 'final', f'release-v{number}')
    manifest = read_json(os.path.join(source, 'manifest.json'), f'release {number}')
    if height not in HEIGHTS:
        raise EngineError(f'--height must be one of {", ".join(map(str, HEIGHTS))}; larger sizes need a render, not a copy')

    def fill(out, n):
        files = []
        for f in manifest['files']:
            if f.get('height'):                             # already a smaller copy; never enlarge it
                continue
            name = os.path.basename(f['file'])
            original = os.path.join(source, name)
            if not os.path.isfile(original) or sha256(original) != f['sha256']:
                raise EngineError(f'{name} no longer matches the release manifest')
            made = f'{name[:-4]}-{height}p.mp4'
            resize(ffmpeg, original, os.path.join(out, made), height)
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

    p = command('stills'); p.add_argument('--formats'); p.add_argument('--look')
    p = command('options', 'character'); p.add_argument('--file', required=True); p.add_argument('--look')
    p = command('sheet', 'character'); p.add_argument('--look')
    p = command('review'); p.add_argument('--draft', type=int, required=True); p.add_argument('--sound', type=int)
    p = command('retime'); p.add_argument('--scale', type=float); p.add_argument('--beat', action='append')
    p = command('release'); p.add_argument('--draft', type=int, required=True); p.add_argument('--sound', type=int)
    p.add_argument('--silent', action='store_true'); p.add_argument('--accept-issues', action='store_true')
    p.add_argument('--also', action='append', default=[])
    p = command('variant'); p.add_argument('--release', type=int, required=True); p.add_argument('--height', type=int, required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'stills':
            formats = None if a.formats is None else [x.strip() for x in a.formats.split(',') if x.strip()]
            out = stills(a.workspace, a.video, formats, a.look)
        elif a.cmd == 'options':
            out = options(a.workspace, a.character, a.file, a.look)
        elif a.cmd == 'sheet':
            out = sheet(a.workspace, a.character, a.look)
        elif a.cmd == 'review':
            out = review(a.workspace, a.video, a.draft, a.sound)
        elif a.cmd == 'retime':
            out = retime(a.workspace, a.video, a.scale, parse_beats(a.beat))
        elif a.cmd == 'release':
            out = release(a.workspace, a.video, a.draft, a.sound, a.silent, a.accept_issues, a.also)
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
