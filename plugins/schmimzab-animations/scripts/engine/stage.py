"""The object a scene draws on: canvas, layout, brand, and measured helpers that record what does not fit."""
import contextlib
import math

import skia

from . import characters as C
from . import draw as D
from . import speech as S
from . import text as T
from .draw import EngineError
from .layout import Layout
from .timeline import PACE


class Stage:
    def __init__(self, brand, fmt, t=1.0, hold_captions=False, motion=None):
        self.brand = brand
        self.L = Layout(fmt)
        # t is what the scene's code sees. In a film it stands still during a pause and runs at the scene's
        # rate; `real` is the unaltered time, which speech and captions follow.
        self.real = t
        self.t = t if motion is None else motion.code_time(t)
        self.energy = None if motion is None else motion.energy
        self.pace = PACE['mid'] if motion is None else motion.pace
        self.surface = skia.Surface(self.L.W, self.L.H)
        self.c = self.surface.getCanvas()
        self.issues = []
        self.captions = []
        self.hold_captions = hold_captions  # a film draws captions itself, above transitions
        self.held = []
        self.motion = motion                # the timeline's scene in a film, None for a still
        self.drawn_names = set()
        self.cues = []                      # scene times at which something appears, for sound
        self.text_boxes = []            # (box, text) for the overlap check
        self.caption_boxes = []
        self.character_boxes = []
        self.zoom, self.shift = 1.0, (0.0, 0.0)     # scene point to screen point, while the camera is on
        self.c.clear(D.color(brand.roles['ground']))

    def color(self, key):
        return self.brand.color(key)

    def issue(self, message):
        if message not in self.issues:
            self.issues.append(message)

    def on_screen(self, box):
        """Where a box drawn by the scene lands in the frame."""
        x, y, w, h = box
        return (x * self.zoom + self.shift[0], y * self.zoom + self.shift[1], w * self.zoom, h * self.zoom)

    def check_box(self, box, what, seen=False, croppable=True):
        """Report `what` leaving the frame. `seen` boxes are already in frame coordinates; a close view may
        crop croppable things."""
        x, y, w, h = box if seen else self.on_screen(box)
        if self.zoom > 1.01 and croppable:
            return                                  # a close view crops people and props on purpose
        if x < -1 or y < -1 or x + w > self.L.W + 1 or y + h > self.L.H + 1:
            self.issue(f'{what} leaves the frame')

    # ------------------------------------------------------------ grounds
    def ground(self, col='ground'):
        self.c.clear(D.color(self.color(col)))

    def room(self, wall='wall', floor='floor', horizon=None):
        L = self.L
        y = horizon if horizon is not None else L.ground - 70
        self.ground(wall)
        D.rect(self.c, 0, y, L.W, L.H - y, self.color(floor))
        D.rect(self.c, 0, y - 10, L.W, 10, D.mix(self.color(wall), self.color(floor), 0.6))

    def frame_bars(self, h=None):
        """Bars across the top and bottom, when the brand sets a frame_bar colour."""
        col = self.brand.roles.get('frame_bar')
        if col is None:
            return
        h = h or self.L.P(22, 34, 22)
        D.rect(self.c, 0, 0, self.L.W, h, col)
        D.rect(self.c, 0, self.L.H - h, self.L.W, h, col)

    # ------------------------------------------------------------ text
    def text(self, s, x, y, size, col='ink', weight='display', align='c', maxw=None, track=0.0, a=255):
        """One line. Shrinks to maxw (or the frame less its margins) and reports text that gets too small."""
        L = self.L
        if maxw is None:
            room = {'c': 2 * min(x, L.W - x), 'l': L.W - x, 'r': x}[align]
            maxw = max(1.0, room - L.margin / 2)
        used = T.fit_size(self.brand, s, weight, size, maxw, track)
        if used < T.MIN_SIZE[L.name]:
            self.issue(f'text too small to read ({used:.0f}px): "{s}"')
        elif used < size * 0.75:
            self.issue(f'text shrunk to {used / size:.0%} to fit: "{s}"')
        box = T.draw(self.c, self.brand, s, x, y, weight, used, self.color(col), align, a, track * used / size)
        self.check_box(box, f'text "{s}"', croppable=False)
        self.text_boxes.append((self.on_screen(box), s))
        return box

    def label(self, s, cx, cy, size=34, col='card_ink', bar='card_ground', maxw=None, a=255, edge=None):
        """A pill with a short label, sized from the measured text."""
        maxw = maxw or self.L.W - 2 * self.L.margin - size * 1.4
        used = T.fit_size(self.brand, s, 'label', size, maxw)
        w = T.width(self.brand, s, 'label', used) + used * 1.4
        h = used * 1.9
        D.rrect(self.c, cx - w / 2, cy - h / 2, w, h, h / 2, self.color(bar), a,
                edge=None if edge is None else self.color(edge))
        self.check_box((cx - w / 2, cy - h / 2, w, h), f'label "{s}"', croppable=False)
        self.text(s, cx, cy, used, col, 'label', a=a)
        return (cx - w / 2, cy - h / 2, w, h)

    def panel(self, x, y, w, h, title=None, col='panel', edge='panel_edge', r=20, title_size=30):
        D.rrect(self.c, x, y, w, h, r, self.color(col), edge=self.color(edge))
        self.check_box((x, y, w, h), f'panel "{title or ""}"')
        if title:
            self.text(title, x + 30, y + title_size * 1.3, title_size, 'accent', 'display', 'l', maxw=w - 60)

    def paragraph(self, s, cx, cy, size, col='ink', weight='display', maxw=None, max_lines=3, leading=1.28):
        """Balanced wrapped text centred on (cx, cy)."""
        maxw = maxw or self.L.W - 2 * self.L.margin
        lines = T.balance(self.brand, s, weight, size, maxw, max_lines)
        used = min([size] + [T.fit_size(self.brand, t, weight, size, maxw) for t in lines])
        for i, t in enumerate(lines):
            self.text(t, cx, cy + (i - (len(lines) - 1) / 2) * used * leading, used, col, weight, maxw=maxw)
        return len(lines), used

    def caption(self, s):
        """The caption bar: at most two lines, at the layout's caption height."""
        if not s:
            return None
        L, b = self.L, self.brand
        self.captions.append(s)
        s = T.apply_case(s, b.captions_case)
        size = T.CAPTION_SIZE[L.name]
        maxw = L.W - 2 * L.margin - 80
        lines = T.balance(b, s, 'display', size, maxw, 2)
        used = min([size] + [T.fit_size(b, t, 'display', size, maxw) for t in lines])
        if used < size * 0.85:
            self.issue(f'caption too long for two lines at full size: "{s}"')
        w = max(T.width(b, t, 'display', used) for t in lines) + used * 1.5
        lh = used * 1.3
        h = lh * len(lines) + used * 0.7
        cy = min(L.cap_y, L.H - h / 2 - 40)
        box = (L.cx - w / 2, cy - h / 2, w, h)
        placed = (box, lines, used, cy, lh)
        if self.hold_captions:
            self.held.append(placed)
        else:
            self._draw_caption(self.c, placed)
        self.check_box(box, f'caption "{s}"', seen=True, croppable=False)
        self.caption_boxes.append(box)
        return box

    def draw_captions(self, canvas, alpha=1.0):
        """Draw the captions held back by hold_captions, faded as one piece."""
        if alpha <= 0 or not self.held:
            return
        if alpha < 1:
            canvas.saveLayerAlpha(None, int(round(alpha * 255)))
        for placed in self.held:
            self._draw_caption(canvas, placed)
        if alpha < 1:
            canvas.restore()

    def _draw_caption(self, canvas, placed):
        (x, y, w, h), lines, used, cy, lh = placed
        D.rrect(canvas, x, y, w, h, min(h / 2, used * 0.75), self.color('caption_bar'))
        for i, t in enumerate(lines):
            T.draw(canvas, self.brand, t, self.L.cx, cy + (i - (len(lines) - 1) / 2) * lh, 'display', used,
                   self.color('caption_ink'))

    # ------------------------------------------------------------ characters
    def character(self, name, x, y, scale=None, **pose):
        """A workspace character with its feet at (x, y). pose: face, mood, arms, talk, blink, shadow, turn,
        gaze, lean.
        In a film it breathes, blinks and talks when the timeline says so, unless the pose sets those."""
        k = self.L.k if scale is None else scale
        self.drawn_names.add(name)
        if self.motion is not None:
            held = self.motion.held(self.real)
            film_t = self.motion.start + held
            size = self.pace['motion']
            voice = self.motion.syllables.get(name, [])
            talk = S.openness(voice, self.real)
            pose.setdefault('talk', talk)
            pose.setdefault('blink', S.blink(name, film_t))
            phase = (sum(map(ord, name)) % 17) / 17 * 2 * math.pi
            pose.setdefault('stretch', 1 + size * (0.006 * math.sin(2 * math.pi * film_t / 3.4 + phase) + 0.008 * talk))
            for who, at, length in self.motion.speech:
                if who == name and at <= self.real < at + length:
                    ramp = D.smooth(min(self.real - at, at + length - self.real) / 0.2)     # eased in and out
                    pose.setdefault('tilt', size * 2.4 * ramp * math.sin(2 * math.pi * held * 0.9 + phase))
                    face = S.MOODS[self.motion.moods.get((who, at), 'neutral')]['face']
                    if face:                                # the face follows the voice unless the scene set one
                        pose.setdefault('mood', face)
        spec = C.load(self.brand.workspace, name)
        C.draw(self.c, spec, x, y, k, **pose)
        tall = spec['height']
        head = (x - 118 * k, y - 585 * k * tall, 236 * k, 255 * k * tall)
        self.check_box(head, f'the head of {name}')
        self.character_boxes.append((self.on_screen(head), name))

    # ------------------------------------------------------------ camera and colour
    @contextlib.contextmanager
    def camera(self):
        """The timeline's camera moves around everything the scene draws; captions are drawn outside it."""
        zoom, x, y, shake = (1.0, 0.5, 0.5, 0.0) if self.motion is None else self.motion.view(self.t)
        W, H = self.L.W, self.L.H
        zoom = max(zoom, 1 + 2.5 * shake / min(W, H))
        if zoom <= 1.0001:
            yield
            return
        # keep the view inside the drawn frame, so no edge ever shows
        wobble = (shake * math.sin(self.t * 47), shake * math.cos(self.t * 61))
        left = min(max(W / 2 - x * W * zoom, W - W * zoom), 0.0) + wobble[0]
        top = min(max(H / 2 - y * H * zoom, H - H * zoom), 0.0) + wobble[1]
        self.zoom, self.shift = zoom, (min(0.0, max(W - W * zoom, left)), min(0.0, max(H - H * zoom, top)))
        self.c.save()
        self.c.translate(*self.shift)
        self.c.scale(zoom, zoom)
        try:
            yield
        finally:
            self.c.restore()

    @contextlib.contextmanager
    def grey(self, amount=1.0):
        """Everything drawn inside loses its colour, 0 to 1. Draw what should stay in colour outside it."""
        amount = max(0.0, min(1.0, float(amount)))
        if amount == 0:
            yield
            return
        keep = 1 - amount
        r, g, b = 0.2126 * amount, 0.7152 * amount, 0.0722 * amount
        matrix = [r + keep, g, b, 0, 0, r, g + keep, b, 0, 0, r, g, b + keep, 0, 0, 0, 0, 0, 1, 0]
        self.c.saveLayer(None, skia.Paint(ColorFilter=skia.ColorFilters.Matrix(matrix)))
        try:
            yield
        finally:
            self.c.restore()

    # ------------------------------------------------------------ movement
    @property
    def gap(self):
        """The suggested seconds between one arrival and the next, at this scene's energy."""
        return self.pace['gap']

    def progress(self, at=0.0, seconds=None):
        """0 before `at`, easing to 1 over `seconds` (longer at low energy unless given). A still is
        always settled, so it returns 1."""
        if self.motion is None:
            return 1.0
        seconds = 0.4 * self.pace['settle'] if seconds is None else seconds
        return D.smooth((self.t - at) / max(seconds, 1e-6))

    def move(self, start, end, at=0.0, seconds=None):
        """A value that eases from start to end. A still shows the end."""
        return start + (end - start) * self.progress(at, seconds)

    def gesture(self, name_from, name_to, at, seconds=None):
        """An arms pose that eases from one named pose to another, for s.character(arms=...)."""
        seconds = 0.35 * self.pace['settle'] if seconds is None else seconds
        return (name_from, name_to, self.progress(at, seconds))

    def feel(self, name_from, name_to, at, seconds=None):
        """A face that changes from one mood to another, for s.character(mood=...)."""
        seconds = 0.3 * self.pace['settle'] if seconds is None else seconds
        return (name_from, name_to, self.progress(at, seconds))

    @contextlib.contextmanager
    def appear(self, at, cx=None, cy=None, how='pop', seconds=None):
        """Everything drawn inside arrives at `at` seconds: 'pop' grows from (cx, cy), 'rise' moves up
        into place, 'fade' only fades. Layout checks see the settled position."""
        if how not in ('pop', 'rise', 'fade'):
            raise EngineError("how must be 'pop', 'rise' or 'fade'")
        if self.motion is not None and at >= self.motion.code_time(self.motion.end_seconds):
            self.issue(f'something is set to appear at {at:g} s, after the scene has ended')
        self.cues.append(float(at) if self.motion is None else self.motion.real_time(at))
        seconds = 0.35 * self.pace['settle'] if seconds is None else seconds
        p = self.progress(at, seconds)
        if p >= 1:
            yield
            return
        self.c.saveLayerAlpha(None, int(round(255 * p)))
        if how == 'pop':
            x, y = self.L.cx if cx is None else cx, self.L.cy if cy is None else cy
            scale = 0.7 + 0.3 * p + 0.12 * self.pace['motion'] * math.sin(math.pi * p)      # a small overshoot
            self.c.translate(x, y)
            self.c.scale(scale, scale)
            self.c.translate(-x, -y)
        elif how == 'rise':
            self.c.translate(0, (1 - p) * 60)
        try:
            yield
        finally:
            self.c.restore()

    def overlaps(self):
        """Report text or faces hidden behind a caption bar, and text over a face. Run after the whole beat is drawn."""
        for box, s in self.text_boxes:
            for head, name in self.character_boxes:
                if _hit(box, _inner(head)):
                    self.issue(f'text "{s}" covers the face of {name}')
        for cap in self.caption_boxes:
            for box, s in self.text_boxes:
                if _hit(cap, box):
                    self.issue(f'caption covers text "{s}"')
            for box, name in self.character_boxes:
                if _hit(cap, box):
                    self.issue(f'caption covers the head of {name}')

    # ------------------------------------------------------------ images and the logo
    def image(self, path, cx, cy, w=None, h=None, a=255):
        img = self.brand.images.get(path)
        if img is None:
            img = self.brand.images[path] = skia.Image.open(path).makeRasterImage()
        iw, ih = img.width(), img.height()
        scale = min((w or 1e9) / iw, (h or 1e9) / ih)
        if scale >= 1e8 / max(iw, ih):
            scale = 1.0
        dw, dh = iw * scale, ih * scale
        if scale > 1.5:
            self.issue(f'image enlarged {scale:.1f}x and may look soft: {path.rsplit("/", 1)[-1]}')
        box = skia.Rect.MakeXYWH(cx - dw / 2, cy - dh / 2, dw, dh)
        sampling = skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear)
        self.c.drawImageRect(img, box, sampling, skia.Paint(Alphaf=a / 255.0))
        self.check_box((box.left(), box.top(), dw, dh), 'image')
        return (box.left(), box.top(), dw, dh)

    def logo(self, cx, cy, w, col='card_ink'):
        """The brand's logo file, or its name as text when the workspace has none."""
        if self.brand.logo_path:
            return self.image(self.brand.logo_path, cx, cy, w=w)
        if not self.brand.name:
            raise EngineError('the brand has neither a logo nor a name')
        name = self.brand.lines[0] if self.brand.lines else self.brand.name
        return self.text(name, cx, cy, w * 0.2, col, maxw=w)


def _inner(box):
    """The face itself, inside the head box."""
    x, y, w, h = box
    return (x + w * 0.15, y + h * 0.2, w * 0.7, h * 0.65)


def _hit(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]
