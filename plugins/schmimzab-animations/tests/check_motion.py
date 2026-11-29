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
from engine import speech as S                           # noqa: E402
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


# ---------------------------------------------------------------- energy, pauses and speed
from engine.timeline import dumps, retime                  # noqa: E402
plain = Timeline(line({'beat': 1, 'seconds': 4}, {'beat': 2, 'seconds': 4}))
check('energy: unset leaves transitions and segment keys as before',
      plain.scenes[1].transition_frames == 10, plain.scenes[1].key())
check('energy: unset adds nothing to a segment key', len(plain.scenes[0].key()) == 8)
loud = Timeline(line({'beat': 1, 'seconds': 4}, {'beat': 2, 'seconds': 4}, {'beat': 3, 'seconds': 4, 'energy': 'low'},
                     energy='high'))
check('energy: sets transition length, and a scene overrides the video',
      [s.transition_frames for s in loud.scenes[1:]] == [6, 15] and [s.energy for s in loud.scenes] == ['high', 'high', 'low'])
held = Timeline(line({'beat': 1, 'seconds': 6, 'pause': {'at': 2, 'seconds': 1}, 'rate': 2})).scenes[0]
check('pause: the picture stands still, then carries on',
      [held.code_time(t) for t in (1, 2, 2.5, 3, 4)] == [2, 4, 4, 4, 6])
check('pause: scene times map back to the film', held.real_time(2) == 1 and held.real_time(6) == 4)
refuses('pause: speech over a pause is refused', line({'beat': 1, 'seconds': 6, 'pause': {'at': 2, 'seconds': 1},
        'speech': [{'who': 'h', 'at': 1.5, 'seconds': 1}]}), 'during the pause')
refuses('pause: past the scene end is refused', line({'beat': 1, 'seconds': 3, 'pause': {'at': 2.5, 'seconds': 1}}), 'past the end')
refuses('energy: unknown name is refused', line({'beat': 1, 'seconds': 3}, energy='wild'), 'energy must be')
full = line({'beat': 1, 'seconds': 6, 'energy': 'low', 'pause': {'at': 2, 'seconds': 1, 'music': 'stop'}}, energy='high')
check('timeline: writing it back keeps energy and pauses', json.loads(dumps(full)) == full)
retime(full, 0.5)
check('retime: pause and movement speed follow the scale',
      full['scenes'][0]['pause'] == {'at': 1.0, 'seconds': 0.5, 'music': 'stop'} and full['scenes'][0]['rate'] == 2.0
      and full['energy'] == 'high' and Timeline(full).frames == 90)
retime(full, 2)
check('retime: scaling back removes the rate', 'rate' not in full['scenes'][0])

# ---------------------------------------------------------------- moods
mood = lambda m: Timeline(line({'beat': 1, 'seconds': 4, 'speech': [{'who': 'a', 'at': 0.5, 'seconds': 2, 'mood': m}]})).scenes[0]
avg = lambda sc: sum(x['pitch'] for x in sc.syllables['a']) / len(sc.syllables['a'])
check('mood: excited is higher and faster than serious',
      avg(mood('excited')) > avg(mood('serious')) + 4 and len(mood('excited').syllables['a']) > len(mood('serious').syllables['a']))
check('mood: neutral adds nothing to a segment key, another mood does',
      len(mood('neutral').key()) == 8 and len(mood('worried').key()) == 9)
refuses('mood: unknown name is refused', line({'beat': 1, 'seconds': 4, 'speech': [{'who': 'a', 'at': 0, 'seconds': 1, 'mood': 'meh'}]}), 'mood')

# ---------------------------------------------------------------- retiming
touching = line({'beat': 1, 'seconds': 2, 'speech': [{'who': 'h', 'at': 0.445, 'seconds': 0.555},
                                                     {'who': 'h', 'at': 1.0, 'seconds': 1.0}]})
retime(touching, 0.9)
try:
    check('retime: speech that touched or ended with the scene stays valid', Timeline(touching).frames == 54)
except TimelineError as e:
    check('retime: speech that touched or ended with the scene stays valid', False, str(e))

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
refuses('timeline: unknown transition', line({'beat': 1, 'seconds': 2}, {'beat': 2, 'seconds': 2, 'transition': {'type': 'swirl'}}), 'transition type')
refuses('timeline: transition longer than the scene', line({'beat': 1, 'seconds': 2}, {'beat': 2, 'seconds': 1, 'transition': {'type': 'slide', 'seconds': 2}}), 'as long as')
refuses('timeline: caption ends before it starts', line({'beat': 1, 'seconds': 4, 'caption': {'in': 3, 'out': 2}}), 'ends before')


def said(*entries):
    return line({'beat': 1, 'seconds': 4, 'speech': list(entries)})


check('speech: may run to the end of a scene whose length rounds down',
      len(Timeline(line({'beat': 1, 'seconds': 4.012, 'speech': [{'who': 'a', 'at': 0, 'seconds': 4.012}]})).scenes) == 1)
refuses('speech: needs a speaker', said({'at': 0, 'seconds': 1}), 'needs "who"')
refuses('speech: must end inside the scene', said({'who': 'a', 'at': 3, 'seconds': 2}), 'still talking')
refuses('speech: one voice at a time', said({'who': 'a', 'at': 0, 'seconds': 2}, {'who': 'a', 'at': 1, 'seconds': 1}), 'at once')
one = Timeline(said({'who': 'a', 'at': 0.5, 'seconds': 2}, {'who': 'b', 'at': 1, 'seconds': 1})).scenes[0]
two = Timeline(said({'who': 'a', 'at': 0.5, 'seconds': 2}, {'who': 'b', 'at': 1, 'seconds': 1})).scenes[0]
check('speech: the same timeline gives the same syllables', one.syllables == two.syllables and one.syllables['a'] != one.syllables['b'])
check('speech: syllables stay inside the utterance and never overlap',
      all(0.5 <= x['t'] and x['t'] + x['d'] <= 2.5 + 1e-3 for x in one.syllables['a'])
      and all(x['t'] + x['d'] <= y['t'] for x, y in zip(one.syllables['a'], one.syllables['a'][1:])))
check('speech: babble runs without breaks, about eleven syllables a second',
      max(y['t'] - x['t'] - x['d'] for x, y in zip(one.syllables['a'], one.syllables['a'][1:])) < 0.02
      and 9 <= len(one.syllables['a']) / 2 <= 14, str(len(one.syllables['a'])))
first = one.syllables['a'][0]
check('speech: the mouth opens mid-syllable and is shut outside speech',
      S.openness(one.syllables['a'], first['t'] + first['d'] / 2) > 0.3 and S.openness(one.syllables['a'], 3.5) == 0)
shut = [t / 100 for t in range(2000) if S.blink('a', t / 100)]
check('blink: now and then, briefly', 40 < len(shut) < 120, str(len(shut)))
check('speech: changes the segment key', one.key() != Timeline(line({'beat': 1, 'seconds': 4})).scenes[0].key())

try:
    import skia
except ImportError:
    print('SKIP: skia-python is not installed in this Python; film and render are not tested')
    finish()

from engine import draw as D             # noqa: E402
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

    # ---- pauses and speed in a film
    def slider(s):
        s.ground('#000000')
        D.rect(s.c, s.t * 100, 0, 50, 50, '#FFFFFF')
        with s.appear(3, 100, 100):
            pass

    beats = [dict(n=1, draw=slider)]
    paused = Film(brand, 'square', Timeline(line({'beat': 1, 'seconds': 6, 'rate': 2,
                                                   'pause': {'at': 2, 'seconds': 1}})), beats)
    shot = lambda n: paused.frame(0, n)[0].tobytes()
    check('film: the picture holds through a pause and moves outside it',
          shot(60) == shot(75) == shot(89) and shot(30) != shot(45) and shot(105) != shot(120))
    check('film: an arrival cue is in film time', paused.scene(0, 0).cues == [1.5],
          paused.scene(0, 0).cues)
    check('film: nothing is flagged as arriving too late', not paused.settled(0).issues, paused.settled(0).issues)
    try:
        from engine import sound as SND
    except ImportError:
        print('SKIP: numpy/scipy missing; pause music is not tested')
    else:
        bars = lambda mode: Timeline(line({'beat': 1, 'seconds': 8, 'pause': {'at': 3, 'seconds': 2, 'music': mode}}))
        loud = {m: float(abs(SND.music(bars(m), 'calm')[int(3.2 * SND.SR):int(4.8 * SND.SR)]).max())
                for m in ('keep', 'drop', 'stop')}
        check('sound: music drops or stops during a pause',
              abs(loud['drop'] / loud['keep'] - 0.35) < 0.01 and loud['stop'] == 0, str(loud))
        levels = SND.energies(Timeline(line({'beat': 1, 'seconds': 2}, {'beat': 2, 'seconds': 2, 'energy': 'low'},
                                            {'beat': 3, 'seconds': 2}, energy='high')), {3: 'high'})
        check('sound: energy comes from sound.json, then the scene, then the video', levels == ['mid', 'low', 'high'], str(levels))
        step = Timeline(line({'beat': 1, 'seconds': 6, 'energy': 'low'}, {'beat': 2, 'seconds': 6, 'energy': 'high'}, energy='high'))
        bed = SND.music(step, 'calm')
        power = lambda a, b: float((bed[int(a * SND.SR):int(b * SND.SR)] ** 2).mean() ** 0.5)
        check('sound: a high-energy beat is clearly louder than a low one', power(7, 9) > 1.5 * power(2, 4), f'{power(2, 4)} {power(7, 9)}')

    # ---- camera, colour and transition looks
    def box(s):
        s.ground('#000000')
        D.rect(s.c, 440, 440, 200, 200, '#FF0000')

    flat = Film(brand, 'square', Timeline(line({'beat': 1, 'seconds': 4})), [dict(n=1, draw=box)])
    close = Film(brand, 'square', Timeline(line({'beat': 1, 'seconds': 4, 'camera': [
        {'at': 0, 'seconds': 1, 'zoom': 2.0}, {'at': 2, 'seconds': 1, 'shake': 12}]})), [dict(n=1, draw=box)])
    check('camera: starts wide and eases to a close view',
          pixel(close.frame(0, 0)[0], 380, 540) == (0, 0, 0) and pixel(close.frame(0, 45)[0], 380, 540) == (255, 0, 0)
          and pixel(flat.frame(0, 45)[0], 380, 540) == (0, 0, 0))
    check('camera: shake moves the picture and ends', close.frame(0, 75)[0].tobytes() != close.frame(0, 45)[0].tobytes()
          and close.frame(0, 100)[0].tobytes() == close.frame(0, 45)[0].tobytes())
    edge = Film(brand, 'square', Timeline(line({'beat': 1, 'seconds': 2, 'camera': [{'at': 0, 'seconds': 0.1, 'zoom': 2, 'x': 0, 'y': 0}]})),
                [dict(n=1, draw=lambda s: s.ground('#00FF00'))])
    check('camera: never shows past the frame', pixel(edge.frame(0, 30)[0], 1, 1) == (0, 255, 0) == pixel(edge.frame(0, 30)[0], 1078, 1078))
    refuses('camera: a move must aim or shake', line({'beat': 1, 'seconds': 3, 'camera': [{'at': 0, 'seconds': 1}]}), 'or else')
    from engine.stage import Stage as _S
    g = _S(brand, 'square', 0.0)
    with g.grey(1.0):
        D.rect(g.c, 0, 0, 100, 100, '#FF0000')
    r, gg, bb = pixel(g.surface.makeImageSnapshot(), 50, 50)
    check('colour: grey drains what is drawn inside', r == gg == bb and 40 < r < 70, f'{r} {gg} {bb}')
    wiped = lambda **style: Film(brand, 'square', Timeline(line({'beat': 1, 'seconds': 2},
        {'beat': 2, 'seconds': 2, 'transition': dict(type='wipe', seconds=1, **style)})),
        [dict(n=1, draw=lambda s: s.ground('#FF0000')), dict(n=2, draw=lambda s: s.ground('#0000FF'))]).frame(1, 14)[0]
    tilted = wiped(angle=45)
    check('transition: a tilted wipe reaches further at the top than the bottom',
          pixel(tilted, 700, 20) == (0, 0, 255) and pixel(tilted, 700, 1060) == (255, 0, 0), f'{pixel(tilted, 700, 20)}')
    check('transition: reverse runs from the right', pixel(wiped(reverse=True), 1060, 540) == (0, 0, 255))
    check('transition: a band shows its colour', pixel(wiped(band=300, color='#00FF00'), 560, 540) == (0, 255, 0),
          str(pixel(wiped(band=300, color='#00FF00'), 560, 540)))

    # ---- movement
    from engine import characters as C
    from engine.stage import Stage
    cdir = os.path.join(ws, 'config', 'characters', 'host')
    os.makedirs(cdir)
    json.dump({'name': 'Host'}, open(os.path.join(cdir, 'character.json'), 'w'))
    talk = Timeline(line({'beat': 1, 'seconds': 4, 'speech': [{'who': 'host', 'at': 0.5, 'seconds': 2}]})).scenes[0]

    def person(t, motion, **pose):
        s = Stage(brand, 'square', t, motion=motion)
        s.character('host', 540, 900, **pose)
        return s.surface.makeImageSnapshot().tobytes()

    mouth = talk.syllables['host'][0]
    mid_t = mouth['t'] + mouth['d'] / 2
    check('motion: a talking character differs from a silent one',
          person(mid_t, talk) != person(mid_t, Timeline(line({'beat': 1, 'seconds': 4})).scenes[0]))
    check('motion: a sketch still is unaffected by time', person(0.2, None) == person(2.7, None))
    still = Stage(brand, 'square', 0.0)
    moving = Stage(brand, 'square', 0.5, motion=talk)
    check('motion: a still shows everything settled', still.progress(3) == 1 and still.move(0, 10, at=3) == 10)
    check('motion: easing runs from 0 to 1', moving.progress(0.5) == 0 and 0 < moving.progress(0.3, 0.4) < 1 and moving.progress(0) == 1)

    def box(t, how):
        s = Stage(brand, 'square', t, motion=talk)
        s.ground('#000000')
        with s.appear(1.0, 540, 540, how):
            D.rect(s.c, 440, 440, 200, 200, '#FFFFFF')
        return pixel(s.surface.makeImageSnapshot(), 540, 540), s
    for how in ('pop', 'rise', 'fade'):
        check(f'motion: appear ({how}) is absent before, partial during, whole after',
              box(0.9, how)[0] == (0, 0, 0) and 0 < box(1.15, how)[0][0] < 255 and box(2.0, how)[0] == (255, 255, 255))
    late = Stage(brand, 'square', 1.0, motion=talk)
    with late.appear(9):
        pass
    check('motion: appearing after the scene ends is reported', any('after the scene' in i for i in late.issues))
    check('motion: arms ease between poses',
          C._blend_arms(('down', 'raise', 0.5), 1) != C._blend_arms(('down', 'raise', 0.0), 1))
    ends = dict(sum(C._blend_arms(('down', 'raise', 1.0), 1), []))
    check('motion: a finished gesture matches the named pose', ends == dict(sum(C._arm_targets('raise', 1), [])), str(ends))
    try:
        C.draw(Stage(brand, 'square').c, {}, 0, 0, arms=('down', 'flap', 0.5))
        check('motion: an unknown pose in a gesture is refused', False)
    except EngineError:
        check('motion: an unknown pose in a gesture is refused', True)
    silent = Film(brand, 'square', Timeline(line({'beat': 1, 'seconds': 2, 'speech': [{'who': 'host', 'at': 0, 'seconds': 1}]})), ns['BEATS'])
    check('motion: speech for an undrawn character is reported', any('does not draw' in i for i in silent.scene(0, 0.5).issues))
    for kind in ('wipe', 'iris'):
        f2 = Film(brand, 'square', Timeline(line({'beat': 1, 'seconds': 2}, {'beat': 2, 'seconds': 2, 'transition': {'type': kind, 'seconds': 1}})), ns['BEATS'])
        img = f2.frame(1, 14)[0]
        inside, outside = ((20, 20), (1060, 20)) if kind == 'wipe' else ((540, 540), (5, 5))
        check(f'film: {kind} reveals the new scene over the old',
              pixel(img, *inside) == (0, 0, 255) and pixel(img, *outside) == (255, 0, 0), f'{pixel(img, *inside)} {pixel(img, *outside)}')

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
    # a reused scene keeps its warnings and cues
    scenes_path = os.path.join(vdir, 'source', 'scenes.py')
    original, timing = open(scenes_path).read(), open(tpath).read()
    open(scenes_path, 'a').write("\ndef noisy(s):\n    s.text('x' * 90, 540, 300, 60, maxw=100)\n    with s.appear(0.2):\n        pass\nBEATS[0]['draw'] = noisy\n")
    rc, full, err = run('animate.py', 'render', ws, video, '--formats', 'square', '--jobs', '1')
    number = full['folder'].rsplit('v', 1)[1]
    open(scenes_path, 'a').write("\ndef noisy2(s):\n    with s.appear(0.7):\n        pass\nBEATS[0]['draw'] = noisy2\n")
    rc, part, err = run('animate.py', 'render', ws, video, '--formats', 'square', '--jobs', '1', '--only', '3', '--from', number)
    rep = json.load(open(os.path.join(ws, part['folder'], 'report.json'))) if rc == 0 else {}
    first = next((x for x in rep.get('segments', []) if x['beat'] == 1), {})
    check('render: a reused scene keeps its warnings and cues', rc == 0 and first.get('cues') == [0.2]
          and any(i['beat'] == 1 and 'too small' in i['issue'] for i in rep['issues']), err + str(first))
    open(scenes_path, 'w').write(original)
    rc, _, err = run('animate.py', 'render', ws, video, '--only', '2')
    check('render: --only needs --from', rc == 2 and 'go together' in err, err)
    rc, _, err = run('animate.py', 'render', ws, video, '--jobs', '0')
    check('render: refuses zero jobs', rc == 2, err)
    good = open(os.path.join(vdir, 'source', 'scenes.py')).read()
    open(os.path.join(vdir, 'source', 'scenes.py'), 'a').write('\ndef broken(s):\n    raise KeyError("early")\nBEATS[0]["draw"] = broken\n')
    rc, _, err = run('animate.py', 'check', ws, video, '--formats', 'square')
    check('check: a broken scene is named, not a traceback', rc == 2 and 'beat 1' in err and 'Traceback' not in err, err)
    open(os.path.join(vdir, 'source', 'scenes.py'), 'w').write(good)
    before = sorted(os.listdir(os.path.join(vdir, 'renders')))
    open(os.path.join(vdir, 'source', 'scenes.py'), 'a').write(
        '\ndef late(s):\n    if 0.4 < s.t < 0.6:\n        raise ValueError("boom")\nBEATS[2]["draw"] = late\n')
    for jobs in ('1', '2'):
        rc, _, err = run('animate.py', 'render', ws, video, '--formats', 'square', '--jobs', jobs)
        check(f'render: a scene failing mid-render is named ({jobs} jobs)', rc == 2 and 'beat 3' in err and 'boom' in err, err)
        check(f'render: and leaves nothing behind ({jobs} jobs)', sorted(os.listdir(os.path.join(vdir, 'renders'))) == before)

    # ---- sound
    open(os.path.join(vdir, 'source', 'scenes.py'), 'w').write(SCENES + """
def talker(s):
    s.ground('#FF0000')
    s.character('host', s.L.cx, s.L.ground)
    with s.appear(1.0, 100, 100):
        s.label('New', 200, 200)
    s.caption('First caption.')
BEATS[0]['draw'] = talker
""")
    json.dump(line({'beat': 1, 'seconds': 4, 'speech': [{'who': 'host', 'at': 0.5, 'seconds': 2}]},
                   {'beat': 2, 'seconds': 3, 'transition': {'type': 'slide', 'seconds': 0.5}},
                   {'beat': 3, 'seconds': 3}), open(tpath, 'w'))
    rc, pic, err = run('animate.py', 'render', ws, video, '--formats', 'square', '--jobs', '1')
    check('sound: fixture draft renders', rc == 0, err)
    number = pic['folder'].rsplit('v', 1)[1]
    ddir = os.path.join(ws, pic['folder'])

    def picture_md5(path):
        return subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-map', '0:v', '-c', 'copy', '-f', 'md5', '-'],
                              capture_output=True, text=True).stdout

    rc, out, err = run('animate.py', 'music', ws, video, '--draft', number)
    check('music: one audio file per style', rc == 0 and len(out['options']) == 3
          and all(os.path.getsize(os.path.join(ws, o['file'])) > 1000 for o in out['options']), err)
    rc, _, err = run('animate.py', 'sound', ws, video, '--draft', number)
    check('sound: music must be chosen', rc == 2 and 'choose the music' in err, err)
    rc, out, err = run('animate.py', 'sound', ws, video, '--draft', number, '--music', 'calm')
    check('sound: mixes', rc == 0, err)
    if rc == 0:
        m = out['measured']
        check('sound: voices sit over the music', 12.5 <= m['voice_over_music_db'] <= 13.5, str(m))
        check('sound: peaks stay under the ceiling', m['peak_dbfs'] <= -1.4, str(m))
        check('sound: loudness measured', isinstance(m['loudness_lufs'], float), str(m))
        check('sound: effects from the slide and the appearing label', out['effects'] == 2, str(out['effects']))
        check('sound: says nobody has heard it', out['heard'] is False)
        made = os.path.join(ws, out['films'][0])
        silent = os.path.join(ddir, f'{video}-square.mp4')
        check('sound: picture is copied, not re-encoded', picture_md5(made) == picture_md5(silent))
        probe = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,duration', '-of', 'json', made],
                               capture_output=True, text=True)
        streams = {s['codec_type']: float(s['duration']) for s in json.loads(probe.stdout)['streams']}
        check('sound: audio and picture are the same length', abs(streams['audio'] - streams['video']) < 0.05, str(streams))
        json.dump({'music': 'bright', 'energy': {'2': 'high'}, 'effects': False}, open(os.path.join(vdir, 'source', 'sound.json'), 'w'))
        rc, out2, err = run('animate.py', 'sound', ws, video, '--draft', number)
        check('sound: settings file chooses music, energy and effects; a new version', rc == 0 and out2['music'] == 'bright'
              and out2['energy'] == ['low', 'high', 'low'] and out2['effects'] == 0 and out2['version'] == 2, err)
    for bad, word in (({'music': ['calm']}, 'name of a style'), ({'musik': 'calm'}, 'unknown settings'), ({'energy': {'9': 'low'}}, 'lacks'), ({'energy': {'1': 'loud'}}, 'energy must')):
        json.dump(bad, open(os.path.join(vdir, 'source', 'sound.json'), 'w'))
        rc, _, err = run('animate.py', 'sound', ws, video, '--draft', number, '--music', 'calm')
        check(f'sound: refuses {list(bad)[0]} ({word})', rc == 2 and word in err and 'Traceback' not in err, err)
    check('sound: failed runs leave no partial folder', not [n for n in os.listdir(ddir) if n.endswith('.partial')])
    os.unlink(os.path.join(vdir, 'source', 'sound.json'))
    json.dump({'name': 'Host', 'voice_pitch': 5}, open(os.path.join(cdir, 'character.json'), 'w'))
    rc, _, err = run('animate.py', 'sound', ws, video, '--draft', number, '--music', 'calm')
    check('sound: refuses a bad voice pitch', rc == 2 and 'voice_pitch' in err, err)
    rc, _, err = run('animate.py', 'sound', ws, video, '--draft', '99', '--music', 'calm')
    check('sound: refuses a missing draft', rc == 2 and 'no finished draft' in err, err)

    pyc = [r for r, _, _ in os.walk(os.path.dirname(HERE)) if '__pycache__' in r] + \
          [r for r, _, _ in os.walk(ws) if '__pycache__' in r]
    check('no __pycache__ left behind', not pyc, str(pyc))

finish()
