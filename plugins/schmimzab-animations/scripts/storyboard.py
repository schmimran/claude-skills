#!/usr/bin/env python3
"""Draw sketch storyboard stills from a video's scene file. Run with the plugin's Python environment.

    storyboard.py render <workspace> <video-dir-name> [--file storyboard/sketch.py] [--formats landscape,portrait] [--look NAME]
    storyboard.py characters <workspace> [--look NAME]      a sheet of the workspace's characters

Each run writes a new numbered folder or file and never overwrites an earlier one.
The scene file is Python and is executed: only run a file written for this workspace.
Exit code 2 is a refusal; 3 means the drawing packages are not installed. See references/engine-guide.md.
"""
import argparse
import json
import os
import re
import shutil
import sys
import traceback

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

try:
    import skia
    from engine import characters as C
    from engine import draw as D
    from engine.brand import Brand
    from engine.draw import EngineError
    from engine.layout import FORMATS
    from engine.stage import Stage
except ImportError as e:
    print(json.dumps(dict(error=f'drawing packages are missing in this Python ({e}). See references/engine-guide.md')), file=sys.stderr)
    sys.exit(3)

VIDEO_DIR_RE = re.compile(r'^\d{4}-\d{2}-\d{2}-[a-z0-9]+(-[a-z0-9]+)*$')
THUMB = {'landscape': (480, 270, 3), 'portrait': (270, 480, 5), 'square': (360, 360, 4)}


def require_workspace(path):
    path = os.path.abspath(path)
    if not os.path.isfile(os.path.join(path, 'config', 'workspace.json')):
        raise EngineError(f'{path} is not a workspace')
    return path


def next_version(parent, prefix, suffix=''):
    os.makedirs(parent, exist_ok=True)
    pat = re.compile(re.escape(prefix) + r'(\d+)' + re.escape(suffix) + r'$')
    used = [int(m.group(1)) for m in map(pat.match, os.listdir(parent)) if m]
    return max(used or [0]) + 1


def load_beats(path):
    with open(path, encoding='utf-8') as fh:
        source = fh.read()
    ns = {'__name__': 'sketch', '__file__': path}
    try:
        exec(compile(source, path, 'exec'), ns)
    except Exception:
        raise EngineError('the scene file failed to load:\n' + traceback.format_exc(limit=-2))
    beats = ns.get('BEATS')
    if not isinstance(beats, list) or not beats:
        raise EngineError('the scene file must define BEATS, a non-empty list')
    seen = set()
    for b in beats:
        if not isinstance(b, dict) or not callable(b.get('draw')) or not isinstance(b.get('n'), int):
            raise EngineError('each beat needs a whole number "n" and a function "draw"')
        if b['n'] in seen:
            raise EngineError(f'beat number {b["n"]} appears twice')
        seen.add(b['n'])
    return beats


def sheet(images, labels, fmt, out):
    tw, th, cols = THUMB[fmt]
    cols = min(cols, len(images))
    rows = (len(images) + cols - 1) // cols
    gap, strip = 16, 40
    surface = skia.Surface(cols * tw + (cols + 1) * gap, rows * (th + strip) + (rows + 1) * gap)
    c = surface.getCanvas()
    c.clear(D.color('#2A2A30'))
    f = skia.Font(skia.Typeface.MakeFromName('Helvetica', skia.FontStyle.Bold()), 20)
    sampling = skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear)
    for i, (img, label) in enumerate(zip(images, labels)):
        x = gap + (i % cols) * (tw + gap)
        y = gap + (i // cols) * (th + strip + gap)
        c.drawImageRect(img, skia.Rect.MakeXYWH(x, y, tw, th), sampling)
        c.save()
        c.clipRect(skia.Rect.MakeXYWH(x, y + th, tw, strip))
        c.drawString(label, x + 2, y + th + 28, f, D.fill('#FFFFFF'))
        c.restore()
    surface.makeImageSnapshot().save(out, skia.kPNG)


def video_dir(workspace, video):
    ws = require_workspace(workspace)
    if not VIDEO_DIR_RE.match(video):
        raise EngineError('video must be a folder name under videos/')
    vdir = os.path.join(ws, 'videos', video)
    if not os.path.isdir(vdir):
        raise EngineError(f'no video folder videos/{video}')
    return ws, vdir


def check_formats(formats):
    if not formats or any(f not in FORMATS for f in formats) or len(set(formats)) != len(formats):
        raise EngineError(f'formats must be from: {", ".join(FORMATS)}, each named once')


def render(workspace, video, scene_file=None, formats=('landscape', 'portrait'), look=None):
    ws, vdir = video_dir(workspace, video)
    check_formats(formats)
    scene = os.path.realpath(os.path.join(vdir, scene_file or os.path.join('storyboard', 'sketch.py')))
    if not scene.startswith(os.path.realpath(vdir) + os.sep):
        raise EngineError('the scene file must be inside the video folder')
    if not os.path.isfile(scene):
        raise EngineError(f'no scene file at {scene}')
    brand = Brand.load(ws, look)
    beats = load_beats(scene)
    # draw everything first, so a broken beat leaves no half-written version behind
    drawn = {}
    for fmt in formats:
        for beat in beats:
            stage = Stage(brand, fmt, beat.get('t', 1.0))
            try:
                beat['draw'](stage)
            except EngineError as e:
                raise EngineError(f'beat {beat["n"]} ({fmt}): {e}')
            except Exception:
                raise EngineError(f'beat {beat["n"]} ({fmt}) failed:\n' + traceback.format_exc(limit=-3))
            stage.overlaps()
            drawn[fmt, beat['n']] = (stage.surface.makeImageSnapshot(), stage.issues, stage.captions)
    parent = os.path.join(vdir, 'storyboard')
    n = next_version(parent, 'sketch-v')
    out = os.path.join(parent, f'sketch-v{n}')
    os.makedirs(out)
    shutil.copyfile(scene, os.path.join(out, 'scenes.py'))
    report = dict(version=n, video=video, look=look, formats=list(formats), brand_warnings=brand.warnings,
                  sheets=[], beats=[])
    for fmt in formats:
        images, labels = [], []
        for beat in beats:
            img, issues, captions = drawn[fmt, beat['n']]
            name = f'beat-{beat["n"]:02d}-{fmt}.png'
            img.save(os.path.join(out, name), skia.kPNG)
            images.append(img)
            labels.append('  '.join(str(x) for x in (beat['n'], beat.get('time', ''), beat.get('label', '')) if x != ''))
            report['beats'].append(dict(n=beat['n'], format=fmt, file=name, captions=captions, issues=issues))
        sname = f'sheet-{fmt}.png'
        sheet(images, labels, fmt, os.path.join(out, sname))
        report['sheets'].append(sname)
    with open(os.path.join(out, 'report.json'), 'x', encoding='utf-8') as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
        fh.write('\n')
    return dict(folder=os.path.relpath(out, ws), sheets=report['sheets'], brand_warnings=brand.warnings,
                issues=[dict(beat=b['n'], format=b['format'], issues=b['issues']) for b in report['beats'] if b['issues']])


def character_sheet(workspace, look=None):
    ws = require_workspace(workspace)
    brand = Brand.load(ws, look)
    found = C.names(ws)
    if not found:
        raise EngineError('no characters: add config/characters/<name>/character.json')
    moods = ('neutral', 'happy', 'worried')
    cw, rh, label = 360, 400, 300
    surface = skia.Surface(label + cw * len(moods), rh * len(found))
    c = surface.getCanvas()
    c.clear(D.color(brand.roles['wall']))
    f = skia.Font(skia.Typeface.MakeFromName('Helvetica', skia.FontStyle.Bold()), 28)
    for row, name in enumerate(found):
        spec = C.load(ws, name)
        c.drawString(name, 30, row * rh + rh / 2, f, D.fill(brand.roles['ink']))
        for col, mood in enumerate(moods):
            C.draw(c, spec, label + col * cw + cw / 2, row * rh + rh - 30, 0.6, mood=mood)
    parent = os.path.join(ws, 'config', 'assets', 'reference')
    n = next_version(parent, 'character-sheet-v', '.png')
    out = os.path.join(parent, f'character-sheet-v{n}.png')
    surface.makeImageSnapshot().save(out, skia.kPNG)
    return dict(file=os.path.relpath(out, ws), characters=found)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('render'); p.add_argument('workspace'); p.add_argument('video'); p.add_argument('--file')
    p.add_argument('--formats', default='landscape,portrait'); p.add_argument('--look')
    p = sub.add_parser('characters'); p.add_argument('workspace'); p.add_argument('--look')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'render':
            out = render(a.workspace, a.video, a.file, [x.strip() for x in a.formats.split(',') if x.strip()], a.look)
        else:
            out = character_sheet(a.workspace, a.look)
    except EngineError as e:
        print(json.dumps(dict(error=str(e)), ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
