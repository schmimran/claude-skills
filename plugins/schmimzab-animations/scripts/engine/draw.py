"""Colours, easing, shapes and generic props. Nothing here knows about any brand: callers pass colours in."""
import math

import skia


class EngineError(Exception):
    """A request the engine cannot carry out, with a message a person can act on."""


def rgb(value):
    """'#RRGGBB', '#RGB' or (r, g, b) -> (r, g, b)."""
    if isinstance(value, str):
        h = value.strip().lstrip('#')
        if len(h) == 3:
            h = ''.join(ch * 2 for ch in h)
        if len(h) != 6:
            raise EngineError(f'not a colour: {value!r}')
        try:
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        except ValueError:
            raise EngineError(f'not a colour: {value!r}')
    return tuple(int(v) for v in value[:3])


def color(value, a=255):
    r, g, b = rgb(value)
    return skia.Color(r, g, b, int(max(0, min(255, a))))


def mix(a, b, p):
    a, b = rgb(a), rgb(b)
    return tuple(int(round(a[i] + (b[i] - a[i]) * p)) for i in range(3))


def luminance(value):
    def lin(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in rgb(value))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# ---------------------------------------------------------------- paint
def fill(col, a=255):
    return skia.Paint(AntiAlias=True, Color=color(col, a))


def stroke(col, w, a=255):
    return skia.Paint(AntiAlias=True, Color=color(col, a), Style=skia.Paint.kStroke_Style, StrokeWidth=w,
                      StrokeCap=skia.Paint.kRound_Cap, StrokeJoin=skia.Paint.kRound_Join)


# ---------------------------------------------------------------- easing (used by stills now, motion later)
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def seg(t, a, b):
    return clamp((t - a) / (b - a)) if b > a else (1.0 if t >= b else 0.0)


def smooth(p):
    """Smooth start and stop, 0 to 1."""
    p = clamp(p)
    return p * p * (3 - 2 * p)


def lerp(a, b, p):
    return a + (b - a) * p


def ease_in_out(x):
    return 4 * x * x * x if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def ease_out(x):
    return 1 - (1 - x) ** 3


def pop(t, t0, d=0.38):
    """0 -> 1 with a little overshoot, starting at t0."""
    if t <= t0:
        return 0.0
    x, c1 = seg(t, t0, t0 + d), 1.70158
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


# ---------------------------------------------------------------- shapes (x, y is the top-left unless noted)
def rect(c, x, y, w, h, col, a=255):
    c.drawRect(skia.Rect.MakeXYWH(x, y, w, h), fill(col, a))


def rrect(c, x, y, w, h, r, col, a=255, edge=None, edge_w=4):
    box = skia.Rect.MakeXYWH(x, y, w, h)
    c.drawRoundRect(box, r, r, fill(col, a))
    if edge is not None:
        c.drawRoundRect(box, r, r, stroke(edge, edge_w, a))


def circle(c, cx, cy, r, col, a=255):
    c.drawCircle(cx, cy, r, fill(col, a))


def oval(c, cx, cy, rx, ry, col, a=255):
    c.drawOval(skia.Rect.MakeLTRB(cx - rx, cy - ry, cx + rx, cy + ry), fill(col, a))


def line(c, p0, p1, col, w, a=255):
    c.drawLine(p0[0], p0[1], p1[0], p1[1], stroke(col, w, a))


def path(points, close=True):
    p = skia.Path()
    p.moveTo(*points[0])
    for pt in points[1:]:
        p.lineTo(*pt)
    if close:
        p.close()
    return p


def polygon(c, points, col, a=255):
    c.drawPath(path(points), fill(col, a))


def shadow(c, cx, y, w, a=38):
    oval(c, cx, y + 4, w / 2, w * 0.07 + 6, '#000000', a)


def arrow(c, p0, p1, col, w=8, head=26, a=255):
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    line(c, p0, p1, col, w, a)
    for d in (2.55, -2.55):
        line(c, p1, (p1[0] + head * math.cos(ang + d), p1[1] + head * math.sin(ang + d)), col, w, a)


def tick(c, cx, cy, s, col, p=1.0, w=None):
    """Check mark centred on (cx, cy), drawn on as p goes 0..1."""
    if p <= 0:
        return
    a, b, d = (cx - 0.42 * s, cy + 0.02 * s), (cx - 0.1 * s, cy + 0.32 * s), (cx + 0.46 * s, cy - 0.34 * s)
    w = w or s * 0.2
    p1, p2 = clamp(p / 0.4), clamp((p - 0.4) / 0.6)
    line(c, a, (lerp(a[0], b[0], p1), lerp(a[1], b[1], p1)), col, w)
    if p2 > 0:
        line(c, b, (lerp(b[0], d[0], p2), lerp(b[1], d[1], p2)), col, w)


def cross(c, cx, cy, s, col, w=None):
    w = w or s * 0.2
    line(c, (cx - s * 0.32, cy - s * 0.32), (cx + s * 0.32, cy + s * 0.32), col, w)
    line(c, (cx + s * 0.32, cy - s * 0.32), (cx - s * 0.32, cy + s * 0.32), col, w)


# ---------------------------------------------------------------- generic props
def cloud(c, cx, cy, w, h, col, edge=None, edge_w=6):
    x, y = cx - w / 2, cy - h / 2
    shape = skia.Path()
    shape.addRoundRect(skia.Rect.MakeLTRB(x, y + h * 0.45, x + w, y + h), h * 0.275, h * 0.275)
    for fx, fy, r in ((0.30, 0.55, 0.30), (0.52, 0.38, 0.38), (0.74, 0.58, 0.28)):
        bump = skia.Path()
        bump.addCircle(x + w * fx, y + h * fy, min(r * h, w * 0.26))
        shape = skia.Op(shape, bump, skia.PathOp.kUnion_PathOp)
    c.drawPath(shape, fill(col))
    if edge is not None:
        c.drawPath(shape, stroke(edge, edge_w))


def laptop(c, cx, base, w, body, screen, edge=None):
    """Open laptop sitting on the line y=base. Returns the screen box (x, y, w, h)."""
    sw, sh = w * 0.82, w * 0.52
    x, y = cx - sw / 2, base - sh - w * 0.05
    rrect(c, x, y, sw, sh, w * 0.04, body, edge=edge)
    inner = (x + w * 0.035, y + w * 0.035, sw - w * 0.07, sh - w * 0.07)
    rrect(c, *inner, w * 0.015, screen)
    rrect(c, cx - w / 2, base - w * 0.055, w, w * 0.055, w * 0.025, body, edge=edge)
    return inner


def phone(c, cx, cy, h, body, screen, edge=None):
    """Upright phone centred on (cx, cy). Returns the screen box."""
    w = h * 0.52
    rrect(c, cx - w / 2, cy - h / 2, w, h, w * 0.16, body, edge=edge)
    inner = (cx - w / 2 + w * 0.07, cy - h / 2 + w * 0.12, w * 0.86, h - w * 0.24)
    rrect(c, *inner, w * 0.08, screen)
    return inner


def monitor(c, cx, base, w, body, screen):
    """Desktop monitor standing on y=base. Returns the screen box."""
    sh = w * 0.6
    y = base - sh - w * 0.2
    rect(c, cx - w * 0.04, y + sh, w * 0.08, w * 0.17, body)
    rrect(c, cx - w * 0.18, base - w * 0.05, w * 0.36, w * 0.05, w * 0.02, body)
    rrect(c, cx - w / 2, y, w, sh, w * 0.035, body)
    inner = (cx - w / 2 + w * 0.03, y + w * 0.03, w * 0.94, sh - w * 0.06)
    rrect(c, *inner, w * 0.015, screen)
    return inner


def desk(c, cx, top, w, floor, wood, edge):
    rrect(c, cx - w / 2, top, w, 34, 10, wood)
    rect(c, cx - w * 0.44, top + 34, w * 0.88, floor - top - 34, mix(wood, edge, 0.35))


def server_rack(c, x, y, w, h, body, light, alt, units=7):
    rrect(c, x, y, w, h, 12, body)
    for i in range(units):
        uy = y + 14 + i * (h - 28) / units
        rrect(c, x + 12, uy, w - 24, (h - 28) / units - 10, 6, mix(body, '#ffffff', 0.12))
        circle(c, x + w - 30, uy + ((h - 28) / units - 10) / 2, 6, light if i % 3 else alt)
