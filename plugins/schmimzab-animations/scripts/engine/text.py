"""Measured text: fitting, wrapping and caption bars. Anything that does not fit is reported, not hidden."""
import skia

from .draw import fill

MIN_SIZE = {'landscape': 22, 'portrait': 28, 'square': 24}      # smallest size a phone viewer can read
CAPTION_SIZE = {'landscape': 48, 'portrait': 54, 'square': 44}


def font(brand, weight, size):
    f = skia.Font(brand.typeface(weight), size)
    f.setSubpixel(True)
    f.setEdging(skia.Font.Edging.kAntiAlias)
    return f


def width(brand, s, weight, size, track=0.0):
    return font(brand, weight, size).measureText(s) + track * max(0, len(s) - 1)


def fit_size(brand, s, weight, size, maxw, track=0.0):
    """The largest size up to `size` at which s fits in maxw."""
    w = width(brand, s, weight, size, track)
    return size if w <= maxw else size * maxw / w


def balance(brand, s, weight, size, maxw, max_lines=2):
    """Split into as few lines as fit, as even as possible. Returns the lines (they may still be too wide)."""
    words = s.split()
    best = [s]
    for n in range(1, max_lines + 1):
        options = _splits(words, n)
        if not options:
            break
        best = min(options, key=lambda ls: max(width(brand, t, weight, size) for t in ls))
        if max(width(brand, t, weight, size) for t in best) <= maxw:
            break
    return best


def _splits(words, n):
    if n == 1:
        return [[' '.join(words)]] if words else []
    out = []
    for i in range(1, len(words) - n + 2):
        for rest in _splits(words[i:], n - 1):
            out.append([' '.join(words[:i])] + rest)
    return out


def cap_height(brand, weight):
    m = font(brand, weight, 100).getMetrics()
    return (m.fCapHeight if m.fCapHeight > 0 else 72) / 100.0


def draw(c, brand, s, x, y, weight, size, col, align='c', a=255, track=0.0):
    """y is the vertical centre of the capitals. Returns the box (x, y, w, h) the text covers."""
    f = font(brand, weight, size)
    ch = cap_height(brand, weight) * size
    base = y + ch / 2
    w = width(brand, s, weight, size, track)
    x0 = x - w / 2 if align == 'c' else x - w if align == 'r' else x
    paint = fill(col, a)
    if track:
        cx = x0
        for letter in s:
            c.drawString(letter, cx, base, f, paint)
            cx += f.measureText(letter) + track
    else:
        c.drawString(s, x0, base, f, paint)
    return (x0, y - ch / 2 - size * 0.12, w, ch + size * 0.36)


def apply_case(s, case):
    if case == 'upper':
        return s.upper()
    if case == 'title':
        return ' '.join(w[:1].upper() + w[1:] for w in s.split(' '))
    return s
