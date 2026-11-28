"""Frames of a film: draw the scene (or two, during a transition), then lay captions on top."""
import skia

from .draw import EngineError
from .stage import Stage

SAMPLING = skia.SamplingOptions(skia.FilterMode.kLinear)


def ease(p):
    """Smooth start and stop, 0 to 1."""
    p = max(0.0, min(1.0, p))
    return p * p * (3 - 2 * p)


class Film:
    def __init__(self, brand, fmt, timeline, beats):
        self.brand, self.fmt, self.timeline = brand, fmt, timeline
        self.draws = {b['n']: b['draw'] for b in beats}
        missing = [s.beat for s in timeline.scenes if s.beat not in self.draws]
        if missing:
            raise EngineError(f'the timeline names beats the scene file lacks: {", ".join(map(str, missing))}')

    def scene(self, index, t):
        """The stage for one scene at t seconds into it, drawn without its captions."""
        beat = self.timeline.scenes[index].beat
        stage = Stage(self.brand, self.fmt, t, hold_captions=True)
        self.draws[beat](stage)
        stage.overlaps()
        return stage

    def frame(self, index, n):
        """Frame n of scene `index`. Returns (image, issues as (beat, message))."""
        sc = self.timeline.scenes[index]
        t = n / self.timeline.fps
        cur = self.scene(index, t)
        issues = [(sc.beat, m) for m in cur.issues]
        if index == 0 or n >= sc.transition_frames:
            cur.draw_captions(cur.c, sc.caption_alpha(t))
            return cur.surface.makeImageSnapshot(), issues
        prev = self.timeline.scenes[index - 1]
        before_t = prev.frames / self.timeline.fps + t      # the earlier scene keeps playing underneath
        before = self.scene(index - 1, before_t)
        p = ease((n + 1) / (sc.transition_frames + 1))
        out = skia.Surface(cur.L.W, cur.L.H)
        c = out.getCanvas()
        a, b = before.surface.makeImageSnapshot(), cur.surface.makeImageSnapshot()
        if sc.transition == 'slide':
            shift = round(cur.L.W * p)
            c.drawImage(a, -shift, 0)
            c.drawImage(b, cur.L.W - shift, 0)
        else:
            c.drawImage(a, 0, 0)
            c.drawImage(b, 0, 0, SAMPLING, skia.Paint(Alphaf=p))
        # the earlier caption leaves in the first half, so two captions are never printed over each other
        if prev.caption_alpha(prev.frames / self.timeline.fps - 1 / self.timeline.fps) > 0:
            before.draw_captions(c, max(0.0, 1 - 2 * p))
        cur.draw_captions(c, sc.caption_alpha(t))
        return out.makeImageSnapshot(), issues
