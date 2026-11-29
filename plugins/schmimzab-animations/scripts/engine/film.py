"""Frames of a film: draw the scene (or two, during a transition), then lay captions on top."""
import math

import skia

from . import draw as D
from .draw import EngineError
from .stage import Stage

SAMPLING = skia.SamplingOptions(skia.FilterMode.kLinear)


def transition(c, kind, a, b, p, L, edge):
    """The frame p of the way (0 to 1) from picture a to picture b."""
    if kind == 'slide':
        shift = round(L.W * p)
        c.drawImage(a, -shift, 0)
        c.drawImage(b, L.W - shift, 0)
        return
    c.drawImage(a, 0, 0)
    if kind == 'dissolve':
        c.drawImage(b, 0, 0, SAMPLING, skia.Paint(Alphaf=p))
        return
    path = skia.Path()
    if kind == 'wipe':
        path.addRect(skia.Rect.MakeWH(L.W * p, L.H))
    else:       # iris: a circle opens from the middle until it covers the corners
        radius = math.hypot(L.cx, L.cy) * p
        path.addCircle(L.cx, L.cy, radius)
    c.save()
    c.clipPath(path, skia.ClipOp.kIntersect, True)
    c.drawImage(b, 0, 0)
    c.restore()
    rim = D.stroke(edge, 14 * (1 - p) + 4)
    if kind == 'wipe':
        c.drawLine(L.W * p, 0, L.W * p, L.H, rim)
    else:
        c.drawPath(path, rim)


class Film:
    def __init__(self, brand, fmt, timeline, beats):
        self.brand, self.fmt, self.timeline = brand, fmt, timeline
        self.draws = {b['n']: b['draw'] for b in beats}
        missing = [s.beat for s in timeline.scenes if s.beat not in self.draws]
        if missing:
            raise EngineError(f'the timeline names beats the scene file lacks: {", ".join(map(str, missing))}')

    def scene(self, index, t):
        """The stage for one scene at t seconds into it, drawn without its captions."""
        sc = self.timeline.scenes[index]
        try:
            stage = Stage(self.brand, self.fmt, t, hold_captions=True, motion=sc)
            self.draws[sc.beat](stage)
        except EngineError as e:
            raise EngineError(f'beat {sc.beat} ({self.fmt}): {e}')
        except Exception as e:
            raise EngineError(f'beat {sc.beat} ({self.fmt}) failed at {t:.2f} s: {type(e).__name__}: {e}')
        stage.overlaps()
        speaking = {who for who, at, length in sc.speech if at <= t < at + length}
        for who in sorted(speaking - stage.drawn_names):
            stage.issue(f'the timeline has {who} talking, but the scene does not draw them')
        return stage

    def settled(self, index):
        """The stage at the end of a scene, where everything has arrived. Captions are not drawn yet."""
        return self.scene(index, (self.timeline.scenes[index].frames - 1) / self.timeline.fps)

    def frame(self, index, n):
        """Frame n of scene `index`. Returns (image, issues as (beat, message), this scene's appear cues)."""
        sc = self.timeline.scenes[index]
        t = n / self.timeline.fps
        cur = self.scene(index, t)
        issues = [(sc.beat, m) for m in cur.issues]
        if index == 0 or n >= sc.transition_frames:
            cur.draw_captions(cur.c, sc.caption_alpha(t))
            return cur.surface.makeImageSnapshot(), issues, cur.cues
        prev = self.timeline.scenes[index - 1]
        before_t = prev.frames / self.timeline.fps + t      # the earlier scene keeps playing underneath
        before = self.scene(index - 1, before_t)
        p = D.smooth((n + 1) / (sc.transition_frames + 1))
        out = skia.Surface(cur.L.W, cur.L.H)
        c = out.getCanvas()
        a, b = before.surface.makeImageSnapshot(), cur.surface.makeImageSnapshot()
        transition(c, sc.transition, a, b, p, cur.L, cur.color('accent'))
        # the earlier caption leaves in the first half, so two captions are never printed over each other
        if prev.caption_alpha(prev.frames / self.timeline.fps - 1 / self.timeline.fps) > 0:
            before.draw_captions(c, max(0.0, 1 - 2 * p))
        cur.draw_captions(c, sc.caption_alpha(t))
        return out.makeImageSnapshot(), issues, cur.cues
