"""One adjustable cut-out character. A brand's own characters are settings files in its workspace.

A character stands with its feet at (x, y) and is about 560 units tall at s=1.
Settings: characters/<name>/character.json (see references/engine-guide.md).
"""
import json
import os

import skia

from . import draw as D
from .draw import EngineError

HAIR = ('short', 'bun', 'long', 'bob', 'curly', 'spiky', 'sides', 'none')
BEARD = ('none', 'full', 'short', 'moustache')
TOPS = ('shirt', 'polo', 'hoodie', 'suit', 'tee')
MOODS = ('neutral', 'happy', 'worried', 'surprised', 'stern')
ARMS = ('down', 'hold', 'point', 'wave', 'raise', 'shrug')

DEFAULTS = {
    'skin': '#E8B48C', 'hair': {'style': 'short', 'color': '#2F2420'}, 'beard': {'style': 'none', 'color': None},
    'glasses': False, 'top': {'style': 'shirt', 'color': '#6C8FC0', 'under': '#FFFFFF', 'tie': None},
    'pants': '#2E3445', 'shoes': '#1E1E24', 'lanyard': None, 'badge': None, 'voice_pitch': None,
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
    return out


def load(workspace, name):
    if os.path.basename(name) != name or name in ('', '.', '..'):
        raise EngineError(f'not a character name: {name!r}')
    p = os.path.join(workspace, 'config', 'characters', name, 'character.json')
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
         stretch=1.0, tilt=0.0):
    """face: -1 looks left, 0 ahead, 1 looks right. arms: a name from ARMS, mirrored when face is -1, or
    (from, to, p) to sit part way between two. stretch (breathing) and tilt (head, degrees) are for motion."""
    if mood not in MOODS:
        raise EngineError(f'mood must be one of: {", ".join(MOODS)}')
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
    c.scale(s, s * stretch)
    # legs and shoes
    for side in (-1, 1):
        D.rrect(c, side * 32 - 24, -150, 48, 130, 18, p['pants'])
        D.rrect(c, side * 36 - 36, -30, 72, 30, 15, p['shoes'])
    mirror = -1 if face < 0 else 1
    back_arms, front_arms = _blend_arms(blend, mirror)
    for side, hand in back_arms:
        _arm(c, p, side, hand, top, skin)
    _torso(c, p, top, top_dk, skin_dk)
    for side, hand in front_arms:
        _arm(c, p, side, hand, top, skin)
    if tilt:
        c.rotate(tilt, 0, -330)
    _head(c, p, skin, skin_dk, hair, ink, face, mood, talk, blink)
    c.restore()


def _blend_arms(blend, mirror):
    """The arm positions p of the way from one named pose to another. Layering follows the nearer pose."""
    a, b, p = blend
    p = max(0.0, min(1.0, float(p)))
    ends = [dict((side, t) for group in _arm_targets(name, mirror) for side, t in group) for name in (a, b)]
    back, front = [], []
    near = _arm_targets(b if p >= 0.5 else a, mirror)
    for group, out in zip(near, (back, front)):
        for side, _ in group:
            mixed = tuple(tuple(u + (v - u) * p for u, v in zip(j0, j1)) for j0, j1 in zip(ends[0][side], ends[1][side]))
            out.append((side, mixed))
    return back, front


def _arm_targets(arms, mirror):
    """(side, (elbow, hand)) for arms drawn behind the torso and in front of it."""
    down = lambda side: ((side * 104, -230), (side * 106, -158))
    poses = {
        'down': {-1: down(-1), 1: down(1)},
        'hold': {-1: down(-1), 1: ((104, -218), (48, -222))},
        'point': {-1: down(-1), 1: ((132, -268), (190, -318))},
        'wave': {-1: down(-1), 1: ((138, -282), (146, -392))},
        'raise': {-1: ((-138, -300), (-132, -420)), 1: ((138, -300), (132, -420))},
        'shrug': {-1: ((-112, -222), (-156, -262)), 1: ((112, -222), (156, -262))},
    }[arms]
    back, front = [], []
    for side, (elbow, hand) in poses.items():
        s = side * mirror
        target = (s, ((elbow[0] * mirror, elbow[1]), (hand[0] * mirror, hand[1])))
        (front if arms == 'hold' and side == 1 else back).append(target)
    return back, front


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


def _head(c, p, skin, skin_dk, hair, ink, face, mood, talk, blink):
    hx, hy = 0, -436
    style = p['hair']['style']
    look = max(-1, min(1, face))
    D.rrect(c, -20, -346, 40, 34, 12, skin_dk)
    _hair_back(c, style, hx, hy, hair)
    for side in (-1, 1):
        D.circle(c, hx + side * 96 - look * 6, hy + 14, 18, skin)
    D.oval(c, hx, hy + 4, 98, 104, skin)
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
    for side in (-1, 1):
        cx = fx + side * ex
        if blink > 0.7:
            D.line(c, (cx - 10, ey), (cx + 10, ey), ink, 5)
        else:
            D.oval(c, cx, ey, 11, 15 if mood != 'surprised' else 18, ink)
            D.circle(c, cx + 3, ey - 5, 3.5, '#FFFFFF')
        # brows: (outer end, inner end) offsets from the resting height
        outer, inner = {'neutral': (0, 0), 'happy': (-4, -4), 'worried': (6, -10), 'surprised': (-12, -14), 'stern': (-8, 10)}[mood]
        D.line(c, (cx + side * 18, ey - 32 + outer), (cx - side * 14, ey - 32 + inner), D.mix(hair, '#000000', 0.1) if style != 'sides' else (150, 148, 150), 8)
        D.oval(c, fx + side * 58, hy + 26, 16, 11, '#E8806F', 80)
    c.drawArc(skia.Rect.MakeLTRB(fx - 4, hy + 4, fx + 14, hy + 28), 20, 150, False, D.stroke(skin_dk, 5))
    my = hy + 52
    if beard == 'moustache' or beard == 'full':
        D.oval(c, fx - 16, my - 12, 20, 8, beard_col)
        D.oval(c, fx + 16, my - 12, 20, 8, beard_col)
    if talk > 0.05 or mood == 'surprised':
        o = max(talk, 0.6 if mood == 'surprised' else 0)
        D.oval(c, fx, my + 6, 13 + 7 * o, 4 + 15 * o, (92, 36, 34))
    else:
        m = skia.Path()
        curve = {'neutral': 8, 'happy': 22, 'worried': -12, 'stern': -8}[mood]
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
            c.drawRoundRect(skia.Rect.MakeXYWH(fx + side * ex - 28, ey - 24, 56, 46), 20, 20, frame)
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


def _hair_front(c, style, hx, hy, col):
    if style == 'none':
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
    if style == 'short':
        f.cubicTo(hx + 78, hy - 62, hx - 62, hy - 74, hx - 99, hy - 6)
    else:       # swept fringe for long, bob, bun and curly hair
        f.cubicTo(hx + 84, hy - 40, hx + 28, hy - 74, hx - 16, hy - 70)
        f.cubicTo(hx - 52, hy - 66, hx - 82, hy - 44, hx - 99, hy - 6)
    f.close()
    c.drawPath(f, D.fill(col))
