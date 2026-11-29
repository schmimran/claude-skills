#!/usr/bin/env python3
"""Tests for the drawing engine and storyboard.py, on a made-up brand in a temporary workspace.

    ~/.schmimzab/venv/bin/python -B tests/check_engine.py

Skips (exit 0) when the drawing packages are not installed.
"""
import json
import os
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), 'scripts')
sys.path.insert(0, SCRIPTS)
FAILS = []

try:
    import skia
except ImportError:
    print('SKIP: skia-python is not installed in this Python; the engine is not tested')
    sys.exit(0)

from engine import characters as C           # noqa: E402
from engine import draw as D                 # noqa: E402
from engine.brand import Brand               # noqa: E402
from engine.draw import EngineError          # noqa: E402
from engine.stage import Stage               # noqa: E402


def check(name, cond, detail=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{detail}]' if detail and not cond else ''))
    if not cond:
        FAILS.append(name)


def refuses(name, fn, word):
    try:
        fn()
    except EngineError as e:
        check(name, word in str(e), str(e))
    else:
        check(name, False, 'no error')


def run(tool, *args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    p = subprocess.run([sys.executable, '-B', os.path.join(SCRIPTS, tool), *args], capture_output=True, text=True, env=env)
    return p.returncode, (json.loads(p.stdout) if p.stdout.strip() else None), p.stderr


def pixel(surface, x, y):
    info = skia.ImageInfo.Make(1, 1, skia.kRGBA_8888_ColorType, skia.kUnpremul_AlphaType)
    buf = bytearray(4)
    surface.makeImageSnapshot().readPixels(info, buf, 4, x, y)
    return tuple(buf[:3])


SCENES = '''
def one(s):
    s.room()
    s.character('host', s.L.cx, s.L.ground, mood='happy', arms='wave')
    s.caption('A short caption for the first beat.')
    s.frame_bars()

def two(s):
    s.ground('card_ground')
    s.logo(s.L.cx, s.L.cy, 500)
    s.text('This line is far too long to ever fit inside such a very narrow box', s.L.cx, 200, 60, 'card_ink', maxw=200)
    s.text('Hidden behind the caption', s.L.cx, s.L.cap_y, 40, 'card_ink')
    s.caption('Second beat.')

BEATS = [dict(n=1, time='0-4 s', label='Open', draw=one), dict(n=2, draw=two)]
'''

with tempfile.TemporaryDirectory() as tmp:
    ws = os.path.join(tmp, 'brand')
    rc, _, err = run('workspace.py', 'init', ws, '--brand', 'Example Works')
    check('fixture: workspace created', rc == 0, err)
    run('workspace.py', 'new-video', ws, 'demo', '--date', '2026-01-31')
    video = '2026-01-31-demo'
    bp = os.path.join(ws, 'config', 'brand.json')
    data = json.load(open(bp))
    data.update(url='example.com', captions_case='upper', palette={'plum': '#3A1F5D', 'mint': '#B9F0D5'},
                roles={'ground': '#101010', 'card_ground': 'plum', 'card_ink': 'mint', 'frame_bar': 'mint'},
                looks={'website': {'palette': {'sand': '#EEDDBB'}, 'roles': {'ground': 'sand'}}})
    json.dump(data, open(bp, 'w'))

    # ---- brand
    b = Brand.load(ws)
    check('brand: role resolves a palette name', b.roles['card_ground'] == (0x3A, 0x1F, 0x5D))
    check('brand: unset roles are reported', any('neutral defaults' in w for w in b.warnings))
    check('brand: missing logo and fonts are reported', any('no logo' in w for w in b.warnings) and any('system font' in w for w in b.warnings))
    check('brand: a named look replaces colours', Brand.load(ws, 'website').roles['ground'] == (0xEE, 0xDD, 0xBB)
          and 'plum' not in Brand.load(ws, 'website').palette)
    refuses('brand: unknown look', lambda: Brand.load(ws, 'nope'), 'no look named')
    refuses('brand: unknown colour', lambda: b.color('chartreuse'), 'unknown colour')
    refuses('draw: bad hex', lambda: D.rgb('#12'), 'not a colour')
    low = Brand(dict(data, roles={'caption_bar': '#FFFFFF', 'caption_ink': '#EEEEEE'}), ws)
    check('brand: low contrast is reported', any('low contrast' in w for w in low.warnings), str(low.warnings))

    check('brand: an SVG logo falls back with a warning', (lambda x: x.logo_path is None and any('PNG or JPG' in w for w in x.warnings))(Brand(dict(data, logo='mark.svg'), ws)))
    refuses('brand: null role', lambda: Brand(dict(data, roles={'ink': None}), ws), 'cannot be null')
    refuses('brand: role naming a role', lambda: Brand(dict(data, roles={'ink': 'accent'}), ws), 'not the role')

    # ---- stage
    for fmt, size in (('landscape', (1920, 1080)), ('portrait', (1080, 1920)), ('square', (1080, 1080))):
        s = Stage(b, fmt)
        check(f'stage: {fmt} size', (s.surface.width(), s.surface.height()) == size)
    s = Stage(b, 'landscape')
    s.frame_bars()
    check('stage: ground and frame bar colours land on the canvas',
          pixel(s.surface, 5, 5) == (0xB9, 0xF0, 0xD5) and pixel(s.surface, 500, 500) == (0x10, 0x10, 0x10),
          f'{pixel(s.surface, 5, 5)} {pixel(s.surface, 500, 500)}')
    s.caption('Short and clear.')
    check('stage: a short caption raises nothing', not s.issues, str(s.issues))
    s.caption('An extremely long caption that carries on and on and on well past anything that two lines could ever hold at a readable size, and then keeps going for quite a while longer')
    check('stage: an over-long caption is reported', any('caption too long' in i for i in s.issues), str(s.issues))
    s = Stage(b, 'portrait')
    s.text('Off the edge', -40, 300, 50, maxw=600)
    check('stage: text off the frame is reported', any('leaves the frame' in i for i in s.issues), str(s.issues))

    # ---- characters
    cdir = os.path.join(ws, 'config', 'characters', 'host')
    os.makedirs(cdir)
    json.dump({'name': 'Host', 'glasses': True, 'hair': {'style': 'bun'}, 'badge': {'color': '#FF0000', 'polygons': [[[0, 0], [100, 0], [100, 100]]]}},
              open(os.path.join(cdir, 'character.json'), 'w'))
    spec = C.load(ws, 'host')
    check('characters: defaults filled in', spec['hair']['color'] and spec['top']['style'] == 'shirt')
    for style in C.HAIR:
        for top in C.TOPS:
            C.draw(Stage(b, 'square').c, {'hair': {'style': style}, 'top': {'style': top}, 'beard': {'style': 'full'}}, 500, 800)
    for mood in C.MOODS:
        for arms in C.ARMS:
            C.draw(Stage(b, 'square').c, {}, 500, 800, face=-1, mood=mood, arms=arms, talk=0.5)
    check('characters: every style, mood and pose draws', True)
    plainly = C.merge({})
    for part, values in (('head', C.HEADS), ('build', C.BUILDS), ('brows', C.BROWS), ('nose', C.NOSES)):
        for v in values:
            C.draw(Stage(b, 'square').c, {part: v}, 500, 800, mood=('neutral', 'surprised', 0.5), arms='think', turn=0.5, lean=4)
    check('characters: new parts default to the earlier look',
          (plainly['head'], plainly['build'], plainly['height'], plainly['brows'], plainly['nose']) == ('oval', 'regular', 1.0, 'plain', 'button'))
    for name, spec, word in (('head', {'head': 'cube'}, 'head must be'), ('build', {'build': 5}, 'build must be'),
                             ('height', {'height': 2}, 'height'), ('glasses', {'glasses': 'star'}, 'glasses')):
        refuses(f'characters: refuses a bad {name}', lambda spec=spec: C.merge(spec), word)
    refuses('characters: unknown hair', lambda: C.merge({'hair': {'style': 'mohawk'}}), 'hair style')
    refuses('characters: unknown setting', lambda: C.merge({'wings': True}), 'unknown character settings')
    refuses('characters: path as a name', lambda: C.load(ws, '../host'), 'not a character name')
    rc, out, err = run('storyboard.py', 'characters', ws)
    check('characters: sheet written', rc == 0 and os.path.getsize(os.path.join(ws, out['file'])) > 0, err)
    rc, out2, _ = run('storyboard.py', 'characters', ws)
    check('characters: a second sheet does not overwrite', rc == 0 and out2['file'] != out['file'])

    s = Stage(b, 'landscape')
    s.character('host', 960, 900)
    s.text('Across the face', 960, 470, 50, 'ink')
    s.overlaps()
    check('stage: text over a face is reported', any('covers the face of host' in i for i in s.issues), str(s.issues))

    # ---- storyboard
    vdir = os.path.join(ws, 'videos', video)
    open(os.path.join(vdir, 'storyboard', 'sketch.py'), 'w').write(SCENES)
    rc, out, err = run('storyboard.py', 'render', ws, video)
    check('render: succeeds', rc == 0, err)
    if rc == 0:
        folder = os.path.join(ws, out['folder'])
        files = sorted(os.listdir(folder))
        check('render: stills, sheets, report and a copy of the scenes', files == [
            'beat-01-landscape.png', 'beat-01-portrait.png', 'beat-02-landscape.png', 'beat-02-portrait.png',
            'report.json', 'scenes.py', 'sheet-landscape.png', 'sheet-portrait.png'], str(files))
        img = skia.Image.open(os.path.join(folder, 'beat-01-portrait.png'))
        check('render: portrait still size', (img.width(), img.height()) == (1080, 1920))
        flat = ' '.join(i for e in out['issues'] for i in e['issues'])
        check('render: tiny text reported', 'too small' in flat, flat)
        check('render: text under the caption reported', 'caption covers text "Hidden behind the caption"' in flat, flat)
        check('render: the clean beat has no issues', not [e for e in out['issues'] if e['beat'] == 1], str(out['issues']))
        rc, again, _ = run('storyboard.py', 'render', ws, video, '--formats', 'square')
        check('render: next run makes v2', rc == 0 and again['folder'].endswith('sketch-v2') and os.path.isdir(folder))
        rc, look, err = run('storyboard.py', 'render', ws, video, '--formats', 'square', '--look', 'website')
        check('render: a named look renders', rc == 0, err)
    before = sorted(os.listdir(os.path.join(vdir, 'storyboard')))
    open(os.path.join(vdir, 'storyboard', 'broken.py'), 'w').write(
        'def a(s): pass\ndef b(s): s.character("nobody", 1, 1)\nBEATS=[dict(n=1,draw=a),dict(n=2,draw=b)]\n')
    rc, _, err = run('storyboard.py', 'render', ws, video, '--file', 'storyboard/broken.py')
    check('render: a failing beat is named', rc == 2 and 'beat 2' in err, err)
    check('render: a failed run leaves no version folder', sorted(os.listdir(os.path.join(vdir, 'storyboard'))) == sorted(before + ['broken.py']))
    open(os.path.join(vdir, 'storyboard', 'syntax.py'), 'w').write('def (:\n')
    rc, _, err = run('storyboard.py', 'render', ws, video, '--file', 'storyboard/syntax.py')
    check('render: a scene file that will not load is refused', rc == 2 and 'failed to load' in err, err)
    outside = os.path.join(tmp, 'outside.py')
    open(outside, 'w').write(SCENES)
    rc, _, err = run('storyboard.py', 'render', ws, video, '--file', outside)
    check('render: refuses a scene file outside the video', rc == 2 and 'inside the video' in err)
    rc, _, _ = run('storyboard.py', 'render', ws, '../..')
    check('render: refuses a path as the video', rc == 2)
    rc, _, _ = run('storyboard.py', 'render', ws, video, '--formats', 'tall')
    check('render: refuses an unknown format', rc == 2)
    rc, _, _ = run('storyboard.py', 'render', tmp, video)
    check('render: refuses a non-workspace', rc == 2)

    pyc = [r for r, _, _ in os.walk(os.path.dirname(HERE)) if '__pycache__' in r] + \
          [r for r, _, _ in os.walk(ws) if '__pycache__' in r]
    check('no __pycache__ left behind', not pyc, str(pyc))

print(f'\n{"PASS" if not FAILS else "FAIL: " + ", ".join(FAILS)}')
sys.exit(1 if FAILS else 0)
