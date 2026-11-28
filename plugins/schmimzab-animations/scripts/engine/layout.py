"""One layout object carries every format, so all cuts come from the same scenes."""
from .draw import EngineError

FORMATS = {
    # width, height, ground line, caption centre, character scale, title safe margin
    'landscape': dict(W=1920, H=1080, ground=860, cap_y=978, k=1.0, margin=70),
    'portrait': dict(W=1080, H=1920, ground=1440, cap_y=1640, k=1.12, margin=60),
    'square': dict(W=1080, H=1080, ground=860, cap_y=975, k=0.9, margin=50),
}


class Layout:
    def __init__(self, name):
        if name not in FORMATS:
            raise EngineError(f'unknown format {name!r}; use one of {", ".join(FORMATS)}')
        self.name = name
        self.__dict__.update(FORMATS[name])
        self.land = name == 'landscape'
        self.port = name == 'portrait'
        self.cx, self.cy = self.W / 2, self.H / 2

    def P(self, landscape, portrait, square=None):
        """The value for this format. Square falls back to the portrait value."""
        if self.name == 'landscape':
            return landscape
        if self.name == 'square' and square is not None:
            return square
        return portrait
