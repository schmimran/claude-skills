"""One adjustable cut-out character. A brand's own characters are settings files in its workspace.

A character stands with its feet at (x, y) and is about 560 units tall at s=1.
Settings: characters/<name>/character.json (see references/engine-guide.md).
"""
import contextlib
import json
import os

import skia

from . import draw as D
from .draw import EngineError

HAIR = ('short', 'bun', 'long', 'bob', 'curly', 'spiky', 'sides', 'none', 'ponytail', 'buzz', 'afro')
BEARD = ('none', 'full', 'short', 'moustache')
TOPS = ('shirt', 'polo', 'hoodie', 'suit', 'tee')
MOODS = ('neutral', 'happy', 'worried', 'surprised', 'stern')
ARMS = ('down', 'hold', 'point', 'wave', 'raise', 'shrug', 'open', 'crossed', 'think', 'facepalm')
FRONT = {'hold': (1,), 'crossed': (-1, 1)}                  # hands drawn over the body
OVER = {'think': (1,), 'facepalm': (1,)}                    # hands drawn over the head
HEADS = ('oval', 'round', 'long', 'square', 'heart')
BUILDS = {'slim': 0.84, 'regular': 1.0, 'broad': 1.2}       # how wide the body is
BROWS = {'thin': 5, 'plain': 8, 'thick': 14}
NOSES = ('button', 'small', 'wide', 'long')
EYE_SIZES = {'small': 0.78, 'regular': 1.0, 'large': 1.28}
GLASSES = (False, True, 'round', 'square')
# brows as (outer end, inner end) offsets, mouth curve, and how far the mouth hangs open
FACES = {'neutral': (0, 0, 8, 0.0), 'happy': (-4, -4, 22, 0.0), 'worried': (6, -10, -12, 0.0),
         'surprised': (-12, -14, 8, 0.6), 'stern': (-8, 10, -8, 0.0)}

DEFAULTS = {
    'skin': '#E8B48C', 'hair': {'style': 'short', 'color': '#2F2420'}, 'beard': {'style': 'none', 'color': None},
    'glasses': False, 'top': {'style': 'shirt', 'color': '#6C8FC0', 'under': '#FFFFFF', 'tie': None, 'bow': None},
    'pants': '#2E3445', 'shoes': '#1E1E24', 'lanyard': None, 'badge': None, 'voice_pitch': None,
    'head': 'oval', 'build': 'regular', 'height': 1.0, 'brows': 'plain', 'nose': 'button',
    'eyes': {'color': None, 'size': 'regular'}, 'freckles': False, 'earrings': None,
}


def merge(spec):
    unknown = sorted(set(spec) - set(DEFAULTS) - {'name', 'notes'})
    if unknown:
        raise EngineError(f'unknown character settings: {", ".join(unknown)}')
    out = {}
    for key, default in DEFAULTS.items():
        value = spec.get(key, default)
        if isinstance(default, dict):
            bad = sorted(set(value or {}) - set(default))
            if bad:
                raise EngineError(f'unknown {key} settings: {", ".join(bad)}')
            value = dict(default, **(value or {}))
        out[key] = value
    for key, allowed in (('hair', HAIR), ('beard', BEARD), ('top', TOPS)):
        if out[key]['style'] not in allowed:
            raise EngineError(f'{key} style must be one of: {", ".join(allowed)}')
    for value, allowed, what in ((out['head'], HEADS, 'head'), (out['build'], tuple(BUILDS), 'build'),
                                 (out['brows'], tuple(BROWS), 'brows'), (out['nose'], NOSES, 'nose'),
                                 (out['eyes']['size'], tuple(EYE_SIZES), 'eyes size')):
        if not isinstance(value, str) or value not in allowed:
            raise EngineError(f'{what} must be one of: {", ".join(allowed)}')
    if not any(out['glasses'] is g or out['glasses'] == g for g in GLASSES):
        raise EngineError('glasses must be false, true, "round" or "square"')
    if isinstance(out['height'], bool) or not isinstance(out['height'], (int, float)) or not 0.85 <= out['height'] <= 1.12:
        raise EngineError('height must be a number from 0.85 to 1.12')
    return out


def folder(workspace, name):
    """The character's folder, refusing a name that is a path."""
    if os.path.basename(name) != name or name in ('', '.', '..'):
        raise EngineError(f'not a character name: {name!r}')
    return os.path.join(workspace, 'config', 'characters', name)


def load(workspace, name):
    p = os.path.join(folder(workspace, name), 'character.json')
    try:
        with open(p, encoding='utf-8') as fh:
            spec = json.load(fh)
    except (OSError, ValueError) as e:
        raise EngineError(f'cannot read character {name!r}: {e}')
    return merge(spec)


def names(workspace):
    root = os.path.join(workspace, 'config', 'characters')
    if not os.path.isdir(root):
        return []
    return sorted(n for n in os.listdir(root) if os.path.isfile(os.path.join(root, n, 'character.json')))


# ---------------------------------------------------------------- drawing
def draw(c, spec, x, y, s=1.0, face=0, mood='neutral', arms='down', talk=0.0, blink=0.0, shadow=True,
         stretch=1.0, tilt=0.0, turn=0.0, gaze=0.0, lean=0.0):
    """face: -1 looks left, 0 ahead, 1 looks right. arms: a name from ARMS, mirrored when face is -1, or
    (from, to, p) to sit part way between two; mood takes the same pair form. For motion: stretch
    (breathing), tilt (head, degrees), turn (head only, -1 to 1), gaze (eyes, -1 to 1) and lean (the body
    from the hips, degrees)."""
    feeling = mood if isinstance(mood, (tuple, list)) else (mood, mood, 1.0)
    if len(feeling) != 3 or feeling[0] not in MOODS or feeling[1] not in MOODS:
        raise EngineError(f'mood must be one of: {", ".join(MOODS)}, or (from, to, p) with two of those')
    blend = arms if isinstance(arms, (tuple, list)) else (arms, arms, 1.0)
    if len(blend) != 3 or blend[0] not in ARMS or blend[1] not in ARMS:
        raise EngineError(f'arms must be one of: {", ".join(ARMS)}, or (from, to, p) with two of those')
    p = merge(spec)
    skin = D.rgb(p['skin'])
    skin_dk = D.mix(skin, '#000000', 0.16)
    top = D.rgb(p['top']['color'])
    top_dk = D.mix(top, '#000000', 0.2)
    hair = D.rgb(p['hair']['color'])
    ink = (34, 28, 30)
    if shadow:
        D.shadow(c, x, y, 210 * s)
    c.save()
    c.translate(x, y)
    c.scale(s, s * stretch * p['height'])
    wide = BUILDS[p['build']]
    # legs and shoes
    for side in (-1, 1):
        D.rrect(c, side * 32 * wide - 24 * wide, -150, 48 * wide, 130, 18, p['pants'])
        D.rrect(c, side * 36 * wide - 36, -30, 72, 30, 15, p['shoes'])
    if lean:
        c.rotate(lean, 0, -150)
    mirror = -1 if face < 0 else 1
    back_arms, front_arms, over_arms = _blend_arms(blend, mirror)

    @contextlib.contextmanager
    def body():                             # torso and arms widen with the build; the head does not
        c.save()
        c.scale(wide, 1)
        try:
            yield
        finally:
            c.restore()

    with body():
        for side, hand in back_arms:
            _arm(c, p, side, hand, top, skin)
        _torso(c, p, top, top_dk, skin_dk)
        for side, hand in front_arms:
            _arm(c, p, side, hand, top, skin)
    c.save()
    if tilt:
        c.rotate(tilt, 0, -330)
    _head(c, p, skin, skin_dk, hair, ink, max(-1.0, min(1.0, face + turn)), feeling, talk, blink,
          max(-1.0, min(1.0, gaze)))
    c.restore()
    with body():
        for side, hand in over_arms:
            _arm(c, p, side, hand, top, skin)
    c.restore()


def _blend_arms(blend, mirror):
    """The arm positions p of the way from one named pose to another, in three layers: behind the body,
    over it, and over the head. Layering follows the nearer pose."""
    a, b, p = blend
    p = D.clamp(float(p))
    ends = [dict((side, t) for group in _arm_targets(name, mirror) for side, t in group) for name in (a, b)]
    layers = ([], [], [])
    near = _arm_targets(b if p >= 0.5 else a, mirror)
    for group, out in zip(near, layers):
        for side, _ in group:
            mixed = tuple(tuple(u + (v - u) * p for u, v in zip(j0, j1)) for j0, j1 in zip(ends[0][side], ends[1][side]))
            out.append((side, mixed))
    return layers


def _arm_targets(arms, mirror):
    """(side, (elbow, hand)) for arms drawn behind the torso, in front of it, and over the head."""
    down = lambda side: ((side * 104, -230), (side * 106, -158))
    poses = {
        'down': {-1: down(-1), 1: down(1)},
        'hold': {-1: down(-1), 1: ((104, -218), (48, -222))},
        'point': {-1: down(-1), 1: ((132, -268), (190, -318))},
        'wave': {-1: down(-1), 1: ((138, -282), (146, -392))},
        'raise': {-1: ((-138, -300), (-132, -420)), 1: ((138, -300), (132, -420))},
        'shrug': {-1: ((-112, -222), (-156, -262)), 1: ((112, -222), (156, -262))},
        'open': {-1: ((-122, -232), (-172, -222)), 1: ((122, -232), (172, -222))},
        'crossed': {-1: ((-100, -214), (36, -232)), 1: ((100, -214), (-36, -212))},
        'think': {-1: down(-1), 1: ((108, -244), (30, -352))},
        'facepalm': {-1: down(-1), 1: ((112, -290), (14, -428))},
    }[arms]
    back, front, over = [], [], []
    for side, (elbow, hand) in poses.items():
        s = side * mirror
        target = (s, ((elbow[0] * mirror, elbow[1]), (hand[0] * mirror, hand[1])))
        (over if side in OVER.get(arms, ()) else front if side in FRONT.get(arms, ()) else back).append(target)
    return back, front, over


def _arm(c, p, side, target, top, skin):
    elbow, hand = target
    shoulder = (side * 66, -300)
    short = p['top']['style'] in ('polo', 'tee')
    if short:
        D.line(c, shoulder, elbow, skin, 36)
        D.line(c, elbow, hand, skin, 34)
        D.line(c, shoulder, ((shoulder[0] + elbow[0]) / 2, (shoulder[1] + elbow[1]) / 2), top, 44)
    else:
        D.line(c, shoulder, elbow, D.mix(top, '#000000', 0.08), 40)
        D.line(c, elbow, hand, D.mix(top, '#000000', 0.08), 38)
    D.circle(c, hand[0], hand[1], 24, skin)


def _torso(c, p, top, top_dk, skin_dk):
    style = p['top']['style']
    under = p['top']['under']
    if style == 'hoodie':
        D.oval(c, 0, -318, 76, 34, top_dk)
    body = skia.Path()
    body.addRoundRect(skia.Rect.MakeLTRB(-78, -322, 78, -128), 42, 42)
    c.drawPath(body, D.fill(top))
    c.save()
    c.clipPath(body, skia.ClipOp.kIntersect, True)
    if style == 'suit':
        D.polygon(c, [(-30, -324), (30, -324), (0, -222)], under or '#FFFFFF')
        if p['top']['tie']:
            D.polygon(c, [(-9, -318), (9, -318), (15, -244), (0, -226), (-15, -244)], p['top']['tie'])
        D.line(c, (-34, -322), (-4, -216), top_dk, 9)
        D.line(c, (34, -322), (4, -216), top_dk, 9)
        for by in (-196, -164):
            D.circle(c, 0, by, 6, top_dk)
        if p['top']['bow']:
            for side in (-1, 1):
                D.polygon(c, [(0, -304), (side * 34, -320), (side * 34, -288)], p['top']['bow'])
            D.circle(c, 0, -304, 8, D.mix(p['top']['bow'], '#FFFFFF', 0.18))
    elif style == 'shirt':
        D.line(c, (0, -296), (0, -130), top_dk, 4)
        for side in (-1, 1):
            D.polygon(c, [(side * 4, -300), (side * 36, -322), (side * 30, -286)], D.mix(top, '#ffffff', 0.25))
    elif style == 'polo':
        D.line(c, (0, -318), (0, -266), top_dk, 5)
        for side in (-1, 1):
            D.polygon(c, [(side * 2, -306), (side * 36, -322), (side * 28, -292)], top_dk)
    elif style == 'hoodie':
        for dx in (-16, 16):
            D.line(c, (dx, -308), (dx, -262), '#FFFFFF', 4, 200)
        D.rrect(c, -44, -206, 88, 46, 16, top_dk, 150)
    else:
        c.drawArc(skia.Rect.MakeLTRB(-26, -340, 26, -306), 10, 160, False, D.stroke(top_dk, 6))
    c.restore()
    if p['lanyard']:
        for side in (-1, 1):
            D.line(c, (side * 26, -318), (side * 5, -232), p['lanyard'], 7)
        D.rrect(c, -22, -236, 44, 52, 7, '#FFFFFF', edge=p['lanyard'], edge_w=4)
    badge = p['badge']
    if badge:
        # polygons in a 100x100 box, drawn on the chest
        c.save()
        c.translate(18, -280)
        c.scale(0.46, 0.46)
        for poly in badge['polygons']:
            D.polygon(c, [tuple(pt) for pt in poly], badge['color'])
        c.restore()


def _skull(c, shape, hx, hy, skin):
    if shape == 'oval':
        D.oval(c, hx, hy + 4, 98, 104, skin)
    elif shape == 'round':
        D.oval(c, hx, hy + 6, 107, 104, skin)
    elif shape == 'long':
        D.oval(c, hx, hy + 12, 88, 118, skin)
    elif shape == 'square':
        D.rrect(c, hx - 96, hy - 98, 192, 208, 62, skin)
    else:       # heart: wide at the brow, narrow chin
        h = skia.Path()
        h.moveTo(hx, hy - 100)
        h.cubicTo(hx + 80, hy - 104, hx + 114, hy - 40, hx + 94, hy + 26)
        h.cubicTo(hx + 76, hy + 78, hx + 32, hy + 114, hx, hy + 114)
        h.cubicTo(hx - 32, hy + 114, hx - 76, hy + 78, hx - 94, hy + 26)
        h.cubicTo(hx - 114, hy - 40, hx - 80, hy - 104, hx, hy - 100)
        h.close()
        c.drawPath(h, D.fill(skin))


def _head(c, p, skin, skin_dk, hair, ink, face, feeling, talk, blink, gaze=0.0):
    a, b, mix = feeling
    mix = D.clamp(float(mix))
    mood = b if mix >= 0.5 else a
    outer, inner, curve, hang = (u + (v - u) * mix for u, v in zip(FACES[a], FACES[b]))
    hx, hy = 0, -436
    style = p['hair']['style']
    look = max(-1, min(1, face))
    D.rrect(c, -20, -346, 40, 34, 12, skin_dk)
    _hair_back(c, style, hx, hy, hair)
    for side in (-1, 1):
        D.circle(c, hx + side * 96 - look * 6, hy + 14, 18, skin)
        if p['earrings']:
            D.circle(c, hx + side * 100 - look * 6, hy + 34, 8, p['earrings'])
    _skull(c, p['head'], hx, hy, skin)
    _hair_front(c, style, hx, hy, hair)
    fx = hx + look * 16
    beard = p['beard']['style']
    beard_col = D.rgb(p['beard']['color'] or p['hair']['color'])
    if beard in ('full', 'short'):
        drop = 128 if beard == 'full' else 112
        b = skia.Path()
        b.moveTo(hx - 94, hy + 14)
        b.cubicTo(hx - 92, hy + drop - 20, hx - 44, hy + drop, hx, hy + drop)
        b.cubicTo(hx + 44, hy + drop, hx + 92, hy + drop - 20, hx + 94, hy + 14)
        b.cubicTo(hx + 66, hy + 50, fx + 36, hy + 36, fx, hy + 38)
        b.cubicTo(fx - 36, hy + 36, hx - 66, hy + 50, hx - 94, hy + 14)
        b.close()
        c.drawPath(b, D.fill(beard_col))
    ex, ey = 38, hy - 4
    size = EYE_SIZES[p['eyes']['size']]
    tall = 15 + 3 * (hang / 0.6)                            # wider eyes as surprise comes in
    for side in (-1, 1):
        cx = fx + side * ex
        if blink > 0.7:
            D.line(c, (cx - 10, ey), (cx + 10, ey), ink, 5)
        else:
            px = cx + gaze * 7
            D.oval(c, px, ey, 11 * size, tall * size, ink)
            if p['eyes']['color']:
                D.circle(c, px, ey + 2, 7 * size, p['eyes']['color'])
                D.circle(c, px, ey + 2, 3.5 * size, ink)
            D.circle(c, px + 3, ey - 5, 3.5, '#FFFFFF')
        # brows: (outer end, inner end) offsets from the resting height
        D.line(c, (cx + side * 18, ey - 32 + outer), (cx - side * 14, ey - 32 + inner),
               D.mix(hair, '#000000', 0.1) if style != 'sides' else (150, 148, 150), BROWS[p['brows']])
        D.oval(c, fx + side * 58, hy + 26, 16, 11, '#E8806F', 80)
        if p['freckles']:
            for dx, dy in ((-9, -2), (2, 5), (11, -3)):
                D.circle(c, fx + side * 52 + dx, hy + 24 + dy, 3, skin_dk)
    nose = p['nose']
    if nose == 'small':
        c.drawArc(skia.Rect.MakeLTRB(fx - 1, hy + 10, fx + 10, hy + 24), 20, 150, False, D.stroke(skin_dk, 5))
    elif nose == 'wide':
        c.drawArc(skia.Rect.MakeLTRB(fx - 20, hy + 6, fx + 20, hy + 28), 20, 140, False, D.stroke(skin_dk, 6))
    elif nose == 'long':
        D.line(c, (fx + 2, hy - 2), (fx + 12, hy + 24), skin_dk, 5)
        D.line(c, (fx + 12, hy + 24), (fx - 2, hy + 27), skin_dk, 5)
    else:
        c.drawArc(skia.Rect.MakeLTRB(fx - 4, hy + 4, fx + 14, hy + 28), 20, 150, False, D.stroke(skin_dk, 5))
    my = hy + 52
    if beard == 'moustache' or beard == 'full':
        D.oval(c, fx - 16, my - 12, 20, 8, beard_col)
        D.oval(c, fx + 16, my - 12, 20, 8, beard_col)
    if talk > 0.05 or hang > 0.3:
        o = max(talk, hang)
        D.oval(c, fx, my + 6, 13 + 7 * o, 4 + 15 * o, (92, 36, 34))
    else:
        m = skia.Path()
        m.moveTo(fx - 24, my + (0 if curve >= 0 else 8))
        m.quadTo(fx, my + curve * 1.2 + (0 if curve >= 0 else 2), fx + 24, my + (0 if curve >= 0 else 8))
        if mood == 'happy':
            closed = skia.Path(m)
            closed.close()
            c.drawPath(closed, D.fill('#FFFFFF'))
        c.drawPath(m, D.stroke((92, 44, 38), 7))
    if p['glasses']:
        frame = D.stroke(ink, 7)
        for side in (-1, 1):
            if p['glasses'] == 'round':
                c.drawCircle(fx + side * ex, ey - 1, 29, frame)
            else:
                corner = 6 if p['glasses'] == 'square' else 20
                c.drawRoundRect(skia.Rect.MakeXYWH(fx + side * ex - 28, ey - 24, 56, 46), corner, corner, frame)
        D.line(c, (fx - 10, ey - 4), (fx + 10, ey - 4), ink, 6)


def _hair_back(c, style, hx, hy, col):
    if style == 'long':
        D.rrect(c, hx - 118, hy - 92, 236, 160, 80, col)
        for side in (-1, 1):        # locks either side of the neck, so hair never reads as a beard
            D.rrect(c, hx + side * 86 - 32, hy - 20, 64, 168, 30, col)
    elif style == 'bob':
        D.rrect(c, hx - 116, hy - 98, 232, 190, 90, col)
    elif style == 'bun':
        D.circle(c, hx, hy - 122, 42, col)
        D.oval(c, hx, hy - 14, 108, 108, col)
    elif style == 'curly':
        for dx, dy in ((-92, -20), (-84, -66), (-48, -98), (0, -110), (48, -98), (84, -66), (92, -20), (-98, 24), (98, 24)):
            D.circle(c, hx + dx, hy + dy, 40, col)
    elif style in ('short', 'spiky'):
        D.oval(c, hx, hy - 18, 104, 100, col)
    elif style == 'ponytail':
        D.oval(c, hx + 112, hy + 22, 34, 92, col)
        D.oval(c, hx, hy - 18, 106, 102, col)
    elif style == 'afro':
        D.circle(c, hx, hy - 34, 148, col)


def _hair_front(c, style, hx, hy, col):
    if style == 'none':
        return
    if style == 'buzz':
        cap = skia.Path()
        cap.moveTo(hx - 96, hy - 22)
        cap.cubicTo(hx - 102, hy - 144, hx + 102, hy - 144, hx + 96, hy - 22)
        cap.cubicTo(hx + 62, hy - 70, hx - 62, hy - 70, hx - 96, hy - 22)
        cap.close()
        c.drawPath(cap, D.fill(col, 215))
        return
    if style == 'sides':
        for side in (-1, 1):
            D.oval(c, hx + side * 88, hy - 22, 20, 46, col)
        return
    if style == 'spiky':
        pts = [(hx - 100, hy - 26), (hx - 96, hy - 112), (hx - 62, hy - 90), (hx - 46, hy - 138), (hx - 14, hy - 102),
               (hx + 8, hy - 146), (hx + 36, hy - 102), (hx + 66, hy - 132), (hx + 70, hy - 88), (hx + 104, hy - 96),
               (hx + 100, hy - 26), (hx + 58, hy - 62), (hx - 30, hy - 56), (hx - 78, hy - 48)]
        D.polygon(c, pts, col)
        return
    f = skia.Path()
    f.moveTo(hx - 99, hy - 6)
    f.cubicTo(hx - 106, hy - 96, hx - 40, hy - 116, hx + 8, hy - 110)
    f.cubicTo(hx + 68, hy - 108, hx + 106, hy - 66, hx + 99, hy - 6)
    if style in ('short', 'afro'):
        f.cubicTo(hx + 78, hy - 62, hx - 62, hy - 74, hx - 99, hy - 6)
    else:       # swept fringe for long, bob, bun and curly hair
        f.cubicTo(hx + 84, hy - 40, hx + 28, hy - 74, hx - 16, hy - 70)
        f.cubicTo(hx - 52, hy - 66, hx - 82, hy - 44, hx - 99, hy - 6)
    f.close()
    c.drawPath(f, D.fill(col))
