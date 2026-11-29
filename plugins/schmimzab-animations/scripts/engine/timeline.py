"""The one place a film's timing lives. Picture and sound both read it.

Standard library only, so anything can read it without the drawing packages.

    {"version": 1, "fps": 30,
     "scenes": [{"beat": 1, "seconds": 4},
                {"beat": 2, "seconds": 5, "transition": {"type": "dissolve", "seconds": 0.5},
                 "caption": {"in": 0.5, "out": 5},
                 "speech": [{"who": "host", "at": 1, "seconds": 2}]}]}

A transition may carry its own "angle", "color", "band" and "reverse" over the brand's. A scene's
"camera" is a list of moves, timed like the scene's own movement:
{"at": 0, "seconds": 3, "zoom": 1.3, "x": 0.6, "y": 0.5} eases to that view, and {"at": 2, "seconds": 1,
"shake": 8} shakes.

Optional, all of them: a top-level "energy" ("low", "mid" or "high") that a scene's own "energy"
overrides; "pause": {"at": 3, "seconds": 1, "music": "drop"}, where the picture holds and the music
drops, stops or keeps going; and "rate", how fast the scene's own movement plays (2 is twice as fast).

Scenes play end to end, so the film's length is the sum of "seconds". A scene's transition happens in
its own first moments, over the scene before it. "caption" times are seconds into the scene.
"who" is a character's folder name; "at" and "seconds" are within the scene.
"""
import json
import math

from . import speech as S

FPS_CHOICES = (24, 25, 30, 50, 60)
TRANSITIONS = ('cut', 'dissolve', 'slide', 'wipe', 'iris')
DEFAULT_TRANSITION = ('dissolve', 0.35)
ENERGIES = ('low', 'mid', 'high')
# what each energy does: transition length, how long things take to settle, the suggested gap between
# arrivals, the size of characters' movement, the length of their babble syllables, and the music's tempo
# and level. A film with no energy set behaves as "mid", except that its music keeps the style's own
# tempo and an even level.
PACE = {'low': dict(transition=0.5, settle=1.3, gap=1.6, motion=0.7, syllable=1.2, tempo=96, level_db=-5.0),
        'mid': dict(transition=0.35, settle=1.0, gap=1.0, motion=1.0, syllable=1.0, tempo=120, level_db=-2.0),
        'high': dict(transition=0.2, settle=0.75, gap=0.7, motion=1.4, syllable=0.9, tempo=128, level_db=0.0)}
PAUSE_MUSIC = ('drop', 'stop', 'keep')
STYLE_KEYS = ('angle', 'color', 'band', 'reverse')
SOUND_KEYS = ('opening', 'closing', 'clips_over_music_db', 'speaker')      # brand.json "sound"
MIN_CAPTION_SECONDS = 3.0
CAPTION_FADE_IN, CAPTION_FADE_OUT = 0.3, 0.25
MAX_WORDS_PER_SECOND = 3.0


class TimelineError(ValueError):
    pass


class Scene:
    def __init__(self, beat, seconds, start_frame, frames, fps, kind, trans_frames, cap_in, cap_out, speech=(),
                 energy=None, own_energy=None, pause=None, rate=1.0, style=None, camera=(), moods=None):
        self.moods = moods or {}            # (who, at) -> mood, for speech that has one
        self.style = style or {}            # this transition's own settings, over the brand's
        self.camera = list(camera)          # moves, in order of "at", in the scene's movement time
        self.energy = energy                # the scene's, else the video's, else None
        self.own_energy = own_energy
        self.pause = pause                  # (at, seconds, music) or None
        self.rate = rate
        self.beat = beat
        self.seconds = seconds
        self.start_frame = start_frame
        self.frames = frames
        self.start = start_frame / fps
        self.end_seconds = frames / fps
        self.transition = kind
        self.transition_frames = trans_frames
        self.transition_seconds = trans_frames / fps
        self.caption_in = cap_in
        self.caption_out = cap_out
        self.speech = list(speech)          # (who, at, seconds), in order of "at"
        self.syllables = {}
        for who, at, length in self.speech:
            self.syllables.setdefault(who, []).extend(
                S.syllables(beat, who, at, length, PACE[energy or 'mid']['syllable'],
                            self.moods.get((who, at), 'neutral')))

    def view(self, t):
        """The camera at t seconds into the scene's movement: (zoom, x, y, shake). x and y are the point
        looked at, as fractions of the frame."""
        zoom, x, y, shake = 1.0, 0.5, 0.5, 0.0
        for m in self.camera:
            if t < m['at']:
                continue
            p = min(1.0, (t - m['at']) / m['seconds'])
            if 'shake' in m:
                if p < 1:
                    shake = max(shake, m['shake'] * min(1.0, p / 0.2, (1 - p) / 0.2))
                continue
            e = p * p * (3 - 2 * p)
            zoom += (m.get('zoom', zoom) - zoom) * e
            x += (m.get('x', x) - x) * e
            y += (m.get('y', y) - y) * e
        return zoom, x, y, shake

    @property
    def pace(self):
        return PACE[self.energy or 'mid']

    def held(self, t):
        """t seconds into the scene, with time standing still during the pause."""
        if self.pause is None or t < self.pause[0]:
            return t
        return max(self.pause[0], t - self.pause[1])

    def code_time(self, t):
        """The time the scene's own code sees at t seconds into the scene."""
        return self.held(t) * self.rate

    def real_time(self, code):
        """Seconds into the scene at which the scene's code reaches `code`."""
        t = code / self.rate
        return t + self.pause[1] if self.pause is not None and t >= self.pause[0] else t

    def caption_alpha(self, t):
        """0 to 1 at t seconds into the scene. A caption that runs to the scene's end stays solid
        there; the next scene's cut or transition takes it away."""
        to_end = self.caption_out >= self.end_seconds - 1e-9
        if t < self.caption_in or (t >= self.caption_out and not to_end):
            return 0.0
        a = min(1.0, (t - self.caption_in) / CAPTION_FADE_IN)
        if not to_end:
            a = min(a, (self.caption_out - t) / CAPTION_FADE_OUT)
        return max(0.0, a)

    def key(self):
        """What a rendered segment of this scene depends on, besides the drawing code and brand."""
        key = [self.beat, self.start_frame, self.frames, self.transition, self.transition_frames,
               round(self.caption_in, 4), round(self.caption_out, 4), [list(x) for x in self.speech]]
        extra = {}                          # left out when unset, so earlier drafts still match
        if self.energy is not None:
            extra['energy'] = self.energy
        if self.pause is not None:
            extra['pause'] = list(self.pause[:2])
        if self.rate != 1:
            extra['rate'] = self.rate
        if self.style:
            extra['style'] = self.style
        if self.camera:
            extra['camera'] = self.camera
        if self.moods:
            extra['moods'] = sorted([who, at, mood] for (who, at), mood in self.moods.items())
        return key + [extra] if extra else key


class Timeline:
    def __init__(self, data):
        if not isinstance(data, dict) or data.get('version') != 1:
            raise TimelineError('the timeline must be an object with "version": 1')
        _known(data, ('version', 'fps', 'energy', 'scenes'), 'the timeline')
        self.energy = _energy(data.get('energy'), 'the timeline')
        fps = data.get('fps', 30)
        if fps not in FPS_CHOICES:
            raise TimelineError(f'fps must be one of: {", ".join(map(str, FPS_CHOICES))}')
        entries = data.get('scenes')
        if not isinstance(entries, list) or not entries:
            raise TimelineError('"scenes" must be a non-empty list')
        self.fps = fps
        self.scenes = []
        seen = set()
        elapsed, frame = 0.0, 0
        for i, e in enumerate(entries):
            if not isinstance(e, dict) or not isinstance(e.get('beat'), int):
                raise TimelineError(f'scene {i + 1} needs a whole number "beat"')
            beat = e['beat']
            where = f'beat {beat}'
            _known(e, ('beat', 'seconds', 'transition', 'caption', 'speech', 'energy', 'pause', 'rate', 'camera'), where)
            if beat in seen:
                raise TimelineError(f'{where} appears twice')
            seen.add(beat)
            seconds = _number(e.get('seconds'), f'{where} "seconds"', 0.5, 600)
            # round the running total, not each scene, so frame rounding never accumulates
            elapsed += seconds
            end = int(round(elapsed * fps))
            frames, start, frame = end - frame, frame, end
            own = _energy(e.get('energy'), where)
            energy = own or self.energy
            kind, trans = self._transition(e.get('transition'), i, where, PACE[energy or 'mid']['transition'])
            trans_frames = int(round(trans * fps))
            if trans_frames >= frames:
                raise TimelineError(f'{where}: the transition is as long as the scene')
            cap = e.get('caption') or {}
            if not isinstance(cap, dict):
                raise TimelineError(f'{where} "caption" must be an object')
            _known(cap, ('in', 'out'), f'{where} caption')
            cap_in = _number(cap.get('in', trans_frames / fps), f'{where} caption "in"', 0, seconds)
            cap_out = _number(cap.get('out', frames / fps), f'{where} caption "out"', 0, seconds + 1 / fps)
            if cap_out <= cap_in:
                raise TimelineError(f'{where}: the caption ends before it starts')
            speech = self._speech(e.get('speech'), max(seconds, frames / fps), where)
            pause = self._pause(e.get('pause'), seconds, speech, where)
            rate = _number(e.get('rate', 1), f'{where} "rate"', 0.25, 4)
            self.scenes.append(Scene(beat, seconds, start, frames, fps, kind, trans_frames, cap_in, cap_out, speech,
                                     energy, own, pause, rate,
                                     transition_style(e.get('transition'), kind, f'{where} transition'),
                                     self._camera(e.get('camera'), where), self._moods(e.get('speech'), where)))
        self.frames = frame
        self.seconds = frame / fps

    @property
    def paced(self):
        """Whether any scene has an energy, which makes the music follow it."""
        return any(s.energy for s in self.scenes)

    @staticmethod
    def _transition(value, index, where, usual):
        if value is None:
            return ('cut', 0.0) if index == 0 else (DEFAULT_TRANSITION[0], usual)
        if not isinstance(value, dict):
            raise TimelineError(f'{where} "transition" must be an object')
        _known(value, ('type', 'seconds') + STYLE_KEYS, f'{where} transition')
        kind = value.get('type')
        if kind not in TRANSITIONS:
            raise TimelineError(f'{where}: transition type must be one of: {", ".join(TRANSITIONS)}')
        if kind == 'cut':
            return 'cut', 0.0
        if index == 0:
            raise TimelineError(f'{where} is first, so it has nothing to {kind} from')
        return kind, _number(value.get('seconds', usual), f'{where} transition "seconds"', 0.1, 5)

    @staticmethod
    def _speech(value, length, where):
        if value is None:
            return []
        if not isinstance(value, list):
            raise TimelineError(f'{where} "speech" must be a list')
        out = []
        for e in value:
            if not isinstance(e, dict) or not isinstance(e.get('who'), str) or not e['who']:
                raise TimelineError(f'{where}: each speech entry needs "who", a character name')
            _known(e, ('who', 'at', 'seconds', 'mood'), f'{where} speech')
            at = _number(e.get('at'), f'{where} speech "at"', 0, length)
            seconds = _number(e.get('seconds'), f'{where} speech "seconds"', 0.2, 60)
            if at + seconds > length + 1e-6:
                raise TimelineError(f'{where}: {e["who"]} is still talking when the scene ends')
            out.append((e['who'], at, seconds))
        out.sort(key=lambda x: x[1])
        busy = {}
        for who, at, seconds in out:
            if at < busy.get(who, 0) - 1e-6:
                raise TimelineError(f'{where}: {who} has two speech entries at once')
            busy[who] = at + seconds
        return out

    @staticmethod
    def _moods(value, where):
        out = {}
        for e in value or []:               # shapes are already checked by _speech
            mood = e.get('mood', 'neutral')
            if not isinstance(mood, str) or mood not in S.MOODS:
                raise TimelineError(f'{where}: speech mood must be one of: {", ".join(S.MOODS)}')
            if mood != 'neutral':
                out[e['who'], float(e['at'])] = mood
        return out

    @staticmethod
    def _camera(value, where):
        if value is None:
            return []
        if not isinstance(value, list):
            raise TimelineError(f'{where} "camera" must be a list of moves')
        out = []
        for m in value:
            if not isinstance(m, dict):
                raise TimelineError(f'{where}: each camera move must be an object')
            _known(m, ('at', 'seconds', 'zoom', 'x', 'y', 'shake'), f'{where} camera')
            move = dict(at=_number(m.get('at'), f'{where} camera "at"', 0, 600),
                        seconds=_number(m.get('seconds'), f'{where} camera "seconds"', 0.05, 600))
            aimed = [k for k in ('zoom', 'x', 'y') if k in m]
            if bool(aimed) == ('shake' in m):
                raise TimelineError(f'{where}: a camera move sets "zoom", "x" or "y", or else "shake"')
            for key, lo, hi in (('zoom', 1, 3), ('x', 0, 1), ('y', 0, 1), ('shake', 0, 40)):
                if key in m:
                    move[key] = _number(m[key], f'{where} camera "{key}"', lo, hi)
            out.append(move)
        return sorted(out, key=lambda m: m['at'])

    @staticmethod
    def _pause(value, length, speech, where):
        if value is None:
            return None
        if not isinstance(value, dict):
            raise TimelineError(f'{where} "pause" must be an object')
        _known(value, ('at', 'seconds', 'music'), f'{where} pause')
        at = _number(value.get('at'), f'{where} pause "at"', 0, length)
        seconds = _number(value.get('seconds'), f'{where} pause "seconds"', 0.2, 10)
        if at + seconds > length + 1e-6:
            raise TimelineError(f'{where}: the pause runs past the end of the scene')
        music = value.get('music', 'drop')
        if music not in PAUSE_MUSIC:
            raise TimelineError(f'{where}: pause music must be one of: {", ".join(PAUSE_MUSIC)}')
        for who, start, said in speech:
            if start < at + seconds - 1e-6 and start + said > at + 1e-6:
                raise TimelineError(f'{where}: {who} is talking during the pause')
        return at, seconds, music

    @classmethod
    def load(cls, path):
        try:
            with open(path, encoding='utf-8') as fh:
                data = json.load(fh)
        except FileNotFoundError:
            raise TimelineError(f'no timeline at {path}')
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            raise TimelineError(f'the timeline is not readable JSON: {e}')
        return cls(data)

    def fast_captions(self, captions):
        """captions maps a beat to its words on screen. Returns (beat, words per second) that read too fast."""
        out = []
        for s in self.scenes:
            words = sum(len(c.split()) for c in captions.get(s.beat, []))
            rate = words / (s.caption_out - s.caption_in)
            if rate > MAX_WORDS_PER_SECOND:
                out.append((s.beat, round(rate, 1)))
        return out

    def short_captions(self, beats_with_captions):
        """Beats whose caption is fully visible for less than the minimum."""
        out = []
        for s in self.scenes:
            if s.beat in beats_with_captions and s.caption_out - s.caption_in < MIN_CAPTION_SECONDS:
                out.append((s.beat, round(s.caption_out - s.caption_in, 2)))
        return out


def dumps(data):
    """A timeline as file text, one scene to a line."""
    scenes = ',\n    '.join(json.dumps(e, ensure_ascii=False) for e in data['scenes'])
    energy = '  "energy": %s,\n' % json.dumps(data['energy']) if data.get('energy') else ''
    return ('{\n  "version": 1,\n  "fps": %d,\n%s  "scenes": [\n    %s\n  ]\n}\n' % (data.get('fps', 30), energy, scenes))


def retime(data, scale=None, add=None):
    """Change valid timeline data in place: scale each scene's length and its caption, speech and pause
    times, and its movement rate to match (transition lengths stay), then add seconds to the beats in `add`."""
    for e in data['scenes']:
        if scale is not None:
            length = e['seconds']
            e['seconds'] = round(length * scale, 3)
            for key in ('in', 'out'):
                if key in (e.get('caption') or {}):
                    e['caption'][key] = round(e['caption'][key] * scale, 3)
            for span in (e.get('speech') or []) + ([e['pause']] if e.get('pause') else []):
                # round the two ends, not the length, so spans that touched or ended with the scene still do
                start, end = span['at'], span['at'] + span['seconds']
                span['at'] = round(start * scale, 3)
                new_end = round(end * scale, 3)
                if end <= length + 1e-6:
                    new_end = min(new_end, e['seconds'])
                span['seconds'] = round(new_end - span['at'], 3)
            rate = round(e.pop('rate', 1) / scale, 4)
            if abs(rate - 1) > 0.001:
                e['rate'] = rate
        if e['beat'] in (add or {}):
            e['seconds'] = round(e['seconds'] + add[e['beat']], 3)


def transition_style(value, kind, where):
    """The settings a transition may set for itself (also used for the brand's own), checked."""
    if not value or kind == 'cut':
        return {}
    out = {}
    if 'angle' in value:
        out['angle'] = _number(value['angle'], f'{where} "angle"', -70, 70)
    if 'band' in value:
        out['band'] = _number(value['band'], f'{where} "band"', 0, 800)
    if 'color' in value:
        if not isinstance(value['color'], str):
            raise TimelineError(f'{where} "color" must be a colour name or #RRGGBB')
        out['color'] = value['color']
    if 'reverse' in value:
        if not isinstance(value['reverse'], bool):
            raise TimelineError(f'{where} "reverse" must be true or false')
        out['reverse'] = value['reverse']
    return out


def _energy(value, where):
    if value is not None and value not in ENERGIES:
        raise TimelineError(f'{where}: energy must be one of: {", ".join(ENERGIES)}')
    return value


def _known(obj, keys, where):
    unknown = sorted(set(obj) - set(keys))
    if unknown:
        raise TimelineError(f'{where} has unknown settings: {", ".join(unknown)}')


def _number(v, what, lo, hi):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
        raise TimelineError(f'{what} must be a number from {lo:g} to {hi:g}')
    return float(v)
