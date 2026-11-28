#!/usr/bin/env python3
"""Tests for the timeline, film frames and animate.py, on a made-up brand in a temporary workspace.

    ~/.schmimzab/venv/bin/python -B tests/check_motion.py

The timeline tests need only the standard library. The rest skips (exit 0) without the drawing packages,
and the render tests skip without ffmpeg and ffprobe.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), 'scripts')
sys.path.insert(0, SCRIPTS)
FAILS = []

# engine/__init__ is empty of imports, so the timeline loads without the drawing packages
from engine.timeline import Timeline, TimelineError      # noqa: E402


def check(name, cond, detail=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{detail}]' if detail and not cond else ''))
    if not cond:
        FAILS.append(name)


def finish():
    print(f'\n{"PASS" if not FAILS else "FAIL: " + ", ".join(FAILS)}')
    sys.exit(1 if FAILS else 0)


def refuses(name, data, word):
    try:
        Timeline(data)
    except TimelineError as e:
        check(name, word in str(e), str(e))
    else:
        check(name, False, 'no error')


def line(*scenes, **extra):
    return dict(dict(version=1, fps=30, scenes=list(scenes)), **extra)


# ---------------------------------------------------------------- timeline
t = Timeline(line({'beat': 1, 'seconds': 4}, {'beat': 2, 'seconds': 5}))
check('timeline: length is the sum of scenes', t.seconds == 9 and t.frames == 270)
check('timeline: first scene cuts, later ones dissolve',
      [(s.transition, s.transition_frames > 0) for s in t.scenes] == [('cut', False), ('dissolve', True)])
many = Timeline(line(*({'beat': i, 'seconds': 1.01} for i in range(1, 101))))
check('timeline: frame rounding does not accumulate', many.frames == 3030
      and all(a.start_frame + a.frames == b.start_frame for a, b in zip(many.scenes, many.scenes[1:])), str(many.frames))
s = t.scenes[1]
check('caption: waits for the transition, fades in, stays to the end',
      s.caption_alpha(0) == 0 and 0 < s.caption_alpha(s.caption_in + 0.1) < 1 and s.caption_alpha(4.99) == 1)
early = Timeline(line({'beat': 1, 'seconds': 6, 'caption': {'in': 1, 'out': 3}})).scenes[0]
check('caption: one that ends early fades out', 0 < early.caption_alpha(2.9) < 1 and early.caption_alpha(3.0) == 0)
check('timeline: short captions are listed only for beats that have one',
      Timeline(line({'beat': 1, 'seconds': 2}, {'beat': 2, 'seconds': 2})).short_captions({2})[0][0] == 2
      and len(Timeline(line({'beat': 1, 'seconds': 2})).short_captions(set())) == 0)
refuses('timeline: wrong version', dict(version=2, scenes=[]), 'version')
refuses('timeline: empty', line(), 'non-empty')
refuses('timeline: duplicate beat', line({'beat': 1, 'seconds': 2}, {'beat': 1, 'seconds': 2}), 'twice')
refuses('timeline: unknown key', line({'beat': 1, 'seconds': 2, 'secnods': 3}), 'unknown settings')
refuses('timeline: length not a number', line({'beat': 1, 'seconds': '2'}), 'must be a number')
refuses('timeline: not finite', line({'beat': 1, 'seconds': float('nan')}), 'must be a number')
refuses('timeline: odd frame rate', line({'beat': 1, 'seconds': 2}, fps=29), 'fps')
refuses('timeline: first scene cannot dissolve', line({'beat': 1, 'seconds': 2, 'transition': {'type': 'dissolve'}}), 'nothing to dissolve')
refuses('timeline: unknown transition', line({'beat': 1, 'seconds': 2}, {'beat': 2, 'seconds': 2, 'transition': {'type': 'wipe'}}), 'transition type')
refuses('timeline: transition longer than the scene', line({'beat': 1, 'seconds': 2}, {'beat': 2, 'seconds': 1, 'transition': {'type': 'slide', 'seconds': 2}}), 'as long as')
refuses('timeline: caption ends before it starts', line({'beat': 1, 'seconds': 4, 'caption': {'in': 3, 'out': 2}}), 'ends before')

try:
    import skia
except ImportError:
    print('SKIP: skia-python is not installed in this Python; film and render are not tested')
    finish()

from engine.brand import Brand           # noqa: E402
from engine.draw import EngineError      # noqa: E402
from engine.film import Film             # noqa: E402


def run(tool, *args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    p = subprocess.run([sys.executable, '-B', os.path.join(SCRIPTS, tool), *args], capture_output=True, text=True, env=env)
    return p.returncode, (json.loads(p.stdout) if p.stdout.strip() else None), p.stderr


def pixel(img, x, y):
    info = skia.ImageInfo.Make(1, 1, skia.kRGBA_8888_ColorType, skia.kUnpremul_AlphaType)
    buf = bytearray(4)
    img.readPixels(info, buf, 4, x, y)
    return tuple(buf[:3])


SCENES = '''
def one(s):
    s.ground('#FF0000')
    s.caption('First caption.')

def two(s):
    s.ground('#0000FF')
    s.caption('Second caption.')

def three(s):
    s.ground('#00FF00')

BEATS = [dict(n=1, time='0-1 s', draw=one), dict(n=2, time='1-2 s', draw=two), dict(n=3, time='2-3 s', draw=three)]
'''

with tempfile.TemporaryDirectory() as tmp:
    ws = os.path.join(tmp, "brand's folder")          # a quote and a space must survive the ffmpeg file list
    rc, _, err = run('workspace.py', 'init', ws, '--brand', 'Example Works')
    check('fixture: workspace created', rc == 0, err)
    run('workspace.py', 'new-video', ws, 'demo', '--date', '2026-01-31')
    video = '2026-01-31-demo'
    vdir = os.path.join(ws, 'videos', video)
    brand = Brand.load(ws)
    ns = {}
    exec(SCENES, ns)

    # ---- film frames
    tl = Timeline(line({'beat': 1, 'seconds': 2}, {'beat': 2, 'seconds': 2, 'transition': {'type': 'dissolve', 'seconds': 1}},
                       {'beat': 3, 'seconds': 2, 'transition': {'type': 'slide', 'seconds': 1}}))
    film = Film(brand, 'square', tl, ns['BEATS'])
    mid = pixel(film.frame(1, 14)[0], 20, 20)
    check('film: halfway through a dissolve mixes both scenes', 90 < mid[0] < 170 and 90 < mid[2] < 170, str(mid))
    check('film: after a dissolve only the new scene', pixel(film.frame(1, 30)[0], 20, 20) == (0, 0, 255))
    slid = film.frame(2, 14)[0]
    check('film: a slide shows both scenes side by side',
          pixel(slid, 20, 20) == (0, 0, 255) and pixel(slid, 1060, 20) == (0, 255, 0), f'{pixel(slid, 20, 20)} {pixel(slid, 1060, 20)}')
    y = int(film.scene(0, 1).caption_boxes[0][1] + 8)
    check('film: no caption on the first frame, one once faded in',
          pixel(film.frame(0, 0)[0], 540, y) == (255, 0, 0) and pixel(film.frame(0, 45)[0], 540, y) != (255, 0, 0))
    held = film.scene(0, 1)
    check('film: a scene drawn for a film holds its caption back',
          pixel(held.surface.makeImageSnapshot(), 540, y) == (255, 0, 0) and held.captions == ['First caption.'])
    try:
        Film(brand, 'square', Timeline(line({'beat': 9, 'seconds': 2})), ns['BEATS'])
        check('film: a beat missing from the scenes is refused', False)
    except EngineError as e:
        check('film: a beat missing from the scenes is refused', '9' in str(e))

    if not (shutil.which('ffmpeg') and shutil.which('ffprobe')):
        print('SKIP: ffmpeg or ffprobe is missing; rendering is not tested')
        finish()

    # ---- animate.py
    open(os.path.join(vdir, 'storyboard', 'sketch.py'), 'w').write(SCENES)
    rc, _, err = run('animate.py', 'init', ws, video)
    check('init: refuses with no sketch version', rc == 2 and 'no sketch version' in err, err)
    run('storyboard.py', 'render', ws, video, '--formats', 'square')
    rc, out, err = run('animate.py', 'init', ws, video)
    check('init: builds a timeline from the beat times', rc == 0 and out['seconds'] == 3 and out['beats'] == 3, err)
    tpath = os.path.join(vdir, 'source', 'timeline.json')
    Timeline.load(tpath)
    rc, _, err = run('animate.py', 'init', ws, video)
    check('init: never overwrites', rc == 2 and 'not overwritten' in err, err)
    rc, out, err = run('animate.py', 'check', ws, video, '--formats', 'square')
    check('check: reports captions that are too short', rc == 0 and any('under 3 s' in i['issue'] for i in out['issues']), err)
    check('check: writes nothing', not os.listdir(os.path.join(vdir, 'renders')))

    def frames(path):
        p = subprocess.run(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v', '-show_entries',
                            'stream=nb_read_frames,width,height', '-of', 'json', path], capture_output=True, text=True)
        s = json.loads(p.stdout)['streams'][0]
        return s['width'], s['height'], int(s['nb_read_frames'])

    rc, out, err = run('animate.py', 'render', ws, video, '--formats', 'square', '--jobs', '2')
    check('render: succeeds with workers', rc == 0, err)
    if rc == 0:
        film1 = os.path.join(ws, out['films'][0])
        check('render: the film has every frame', frames(film1) == (1080, 1080, 90), str(frames(film1)))
        check('render: says there is no sound', out['sound'] is False)
        seg = os.path.join(ws, out['folder'], 'segments', 'square')
        check('render: one file per scene', len(os.listdir(seg)) == 3)
        before = open(film1, 'rb').read()
        rc, again, err = run('animate.py', 'render', ws, video, '--formats', 'square', '--jobs', '1', '--only', '2', '--from', '1')
        check('render: --only reuses the other scenes and redraws the one that transitions from it',
              rc == 0 and again['rendered'] == 2 and again['reused'] == 1 and again['also_rendered'] == [3]
              and again['folder'].endswith('draft-v2'), err)
        check('render: the earlier draft is untouched', open(film1, 'rb').read() == before)
        rc, _, err = run('animate.py', 'render', ws, video, '--formats', 'landscape', '--only', '2', '--from', '1')
        check('render: cannot reuse a format never rendered', rc == 2 and 'no landscape' in err, err)
        data = json.load(open(tpath))
        data['scenes'][0]['seconds'] = 1.5
        json.dump(data, open(tpath, 'w'))
        rc, _, err = run('animate.py', 'render', ws, video, '--formats', 'square', '--only', '2', '--from', '1')
        check('render: refuses to reuse a scene whose timing moved', rc == 2 and 'changed timing' in err, err)
    rc, _, err = run('animate.py', 'render', ws, video, '--only', '2')
    check('render: --only needs --from', rc == 2 and 'go together' in err, err)
    rc, _, err = run('animate.py', 'render', ws, video, '--jobs', '0')
    check('render: refuses zero jobs', rc == 2, err)
    before = sorted(os.listdir(os.path.join(vdir, 'renders')))
    open(os.path.join(vdir, 'source', 'scenes.py'), 'a').write(
        '\ndef late(s):\n    if s.t > 0.8:\n        raise ValueError("boom")\nBEATS[2]["draw"] = late\n')
    for jobs in ('1', '2'):
        rc, _, err = run('animate.py', 'render', ws, video, '--formats', 'square', '--jobs', jobs)
        check(f'render: a scene failing mid-render is named ({jobs} jobs)', rc == 2 and 'beat 3' in err and 'boom' in err, err)
        check(f'render: and leaves nothing behind ({jobs} jobs)', sorted(os.listdir(os.path.join(vdir, 'renders'))) == before)

    pyc = [r for r, _, _ in os.walk(os.path.dirname(HERE)) if '__pycache__' in r] + \
          [r for r, _, _ in os.walk(ws) if '__pycache__' in r]
    check('no __pycache__ left behind', not pyc, str(pyc))

finish()
