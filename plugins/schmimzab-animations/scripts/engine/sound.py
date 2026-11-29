"""Synthesised sound for a film: original music, wordless beep voices and quiet effects. No samples.

Needs numpy and scipy. Timing comes from the timeline (speech, transitions, scene starts) and from the
cues the picture records when something appears, so sound has no timing of its own to drift.
"""
import functools
import hashlib
import math
import wave

import numpy as np
from scipy import signal

from .timeline import ENERGIES, PACE, TimelineError

SR = 48000
PAUSE_DEPTH = {'drop': 0.35, 'stop': 0.0}       # how far the music falls during a pause

# Each style is original: a tempo, a four-bar chord loop (MIDI notes) and how busy it is.
STYLES = {
    'calm': dict(about='slow and warm: soft keys and bass, light ticking', bpm=76, swing=0.12, pulse=2,
                 chords=((48, 55, 59, 64), (45, 52, 55, 60), (41, 48, 52, 57), (43, 50, 53, 59))),
    'bright': dict(about='quicker and lighter: plucked notes on the offbeats, a steady kick', bpm=104, swing=0.0, pulse=4,
                   chords=((50, 57, 62, 66), (47, 54, 59, 62), (43, 50, 55, 59), (45, 52, 57, 61))),
    'steady': dict(about='even and understated: a pulsing bass under long chords', bpm=92, swing=0.0, pulse=8,
                   chords=((45, 52, 57, 60), (41, 48, 53, 57), (48, 55, 60, 64), (43, 50, 55, 59))),
}


class SoundError(TimelineError):
    pass


def rng(*parts):
    seed = hashlib.sha256('|'.join(map(str, parts)).encode('utf-8')).digest()[:8]
    return np.random.default_rng(int.from_bytes(seed, 'big'))


def hz(note):
    return 440.0 * 2 ** ((note - 69) / 12.0)


def clock(seconds):
    return np.arange(int(round(seconds * SR))) / SR


def envelope(n, attack, release):
    a, r = min(n // 2, int(attack * SR)), min(n // 2, int(release * SR))
    e = np.ones(n)
    if a:
        e[:a] = np.linspace(0, 1, a)
    if r:
        e[n - r:] *= np.linspace(1, 0, r)
    return e


def band(x, lo, hi):
    return signal.sosfilt(signal.butter(2, [lo, hi], 'band', fs=SR, output='sos'), x)


def low(x, f):
    return signal.sosfilt(signal.butter(2, f, 'low', fs=SR, output='sos'), x)


def place(bus, x, at, gain=1.0, pan=0.0):
    """Add mono x to the stereo bus at `at` seconds. pan -1 left to 1 right, equal power."""
    i = int(round(at * SR))
    if i < 0:
        x, i = x[-i:], 0
    if i >= len(bus) or not len(x):
        return
    x = x[:len(bus) - i]
    angle = (pan + 1) * math.pi / 4
    bus[i:i + len(x), 0] += x * gain * math.cos(angle)
    bus[i:i + len(x), 1] += x * gain * math.sin(angle)


def silence(timeline):
    """An empty stereo bus the length of the film."""
    return np.zeros((int(round(timeline.seconds * SR)), 2))


# ------------------------------------------------------------------ instruments
@functools.lru_cache(maxsize=256)           # the chord loop repeats; callers never change the result
def keys(note, seconds, bright=1.0):
    t = clock(seconds)
    f = hz(note)
    x = sum(a * np.sin(2 * math.pi * f * k * t) * np.exp(-t * (1.2 + 1.6 * k))
            for k, a in ((1, 1.0), (2, 0.35 * bright), (3, 0.14 * bright)))
    return x * envelope(len(t), 0.008, 0.08)


@functools.lru_cache(maxsize=256)           # the chord loop repeats; callers never change the result
def bass(note, seconds):
    t = clock(seconds)
    f = hz(note)
    x = np.sin(2 * math.pi * f * t) + 0.25 * np.sin(4 * math.pi * f * t)
    return x * np.exp(-t * 2.2) * envelope(len(t), 0.01, 0.05)


@functools.lru_cache(maxsize=256)           # the chord loop repeats; callers never change the result
def pad(note, seconds):
    """A soft held tone under a chord, so quiet passages never drop to silence between notes."""
    t = clock(seconds)
    f = hz(note)
    x = np.sin(2 * math.pi * f * t) + np.sin(2 * math.pi * f * 1.004 * t)
    return 0.5 * x * envelope(len(t), 0.5, 0.6)


@functools.lru_cache(maxsize=256)           # the chord loop repeats; callers never change the result
def kick():
    t = clock(0.22)
    return np.sin(2 * math.pi * (50 * t + 55 * (1 - np.exp(-t * 30)) / 30)) * np.exp(-t * 18)


def hat(random):
    t = clock(0.06)
    return band(random.standard_normal(len(t)), 6000, 11000) * np.exp(-t * 90)


def energies(timeline, wanted=None):
    """One of ENERGIES per scene. `wanted` (from sound.json) wins, then the scene's own energy, then the
    video's (mid when unset), one step down for the opener and end card."""
    wanted = wanted or {}
    unknown = sorted(set(wanted) - {s.beat for s in timeline.scenes})
    if unknown:
        raise SoundError(f'energy is set for beats the timeline lacks: {unknown}')
    out = []
    for i, s in enumerate(timeline.scenes):
        usual = timeline.energy or 'mid'
        if i in (0, len(timeline.scenes) - 1):
            usual = ENERGIES[max(0, ENERGIES.index(usual) - 1)]
        e = wanted.get(s.beat, s.own_energy or usual)
        if e not in ENERGIES:
            raise SoundError(f'energy must be one of: {", ".join(ENERGIES)}')
        out.append(e)
    return out


def music(timeline, style, wanted=None):
    """A stereo bed the length of the film, thinner or fuller with each scene's energy, ending on a held chord."""
    if style not in STYLES:
        raise SoundError(f'music must be one of: {", ".join(STYLES)}')
    st = STYLES[style]
    bus = silence(timeline)
    random = rng('music', style)
    # a video with an energy takes its tempo and a level that follows each scene; without one, the
    # style's own tempo and an even level, as before
    paced = timeline.paced
    beat = 60.0 / (PACE[timeline.energy]['tempo'] if timeline.energy else st['bpm'])
    level = energies(timeline, wanted)
    # the last chord starts a little before the end so it can ring out
    last = timeline.seconds - min(3.0, max(1.5, timeline.scenes[-1].end_seconds * 0.5))

    def energy_at(t):
        found = level[0]
        for s, e in zip(timeline.scenes, level):
            if s.start <= t + 1e-6:
                found = e
        return found

    steps = int(last / (beat / 2)) + 1
    for step in range(steps):
        t = step * beat / 2 + (st['swing'] * beat / 2 if step % 2 else 0)
        if t >= last - 0.05:
            break
        bar, in_bar = divmod(step, 8)
        chord = st['chords'][bar % len(st['chords'])]
        e = energy_at(t)
        room = last - t
        if in_bar == 0:                                             # the chord
            for i, note in enumerate(chord[1:]):
                place(bus, keys(note, min(beat * 4, room), 0.6), t + i * 0.018, 0.16, -0.35 + 0.35 * i)
                place(bus, pad(note, min(beat * 4.5, room + 0.4)), t, 0.045, 0.35 - 0.35 * i)
        if in_bar % (8 // st['pulse']) == 0 and (e != 'low' or in_bar == 0):
            place(bus, bass(chord[0], min(beat * 8 / st['pulse'], room)), t, 0.30 if st['pulse'] < 8 else 0.2)
        if e != 'low' and in_bar % 2 == 1:                          # answering notes on the offbeats
            note = chord[1 + (bar + in_bar) % 3] + 12
            place(bus, keys(note, min(beat, room)), t, 0.07, 0.4 if in_bar % 4 == 1 else -0.4)
        driving = paced and e == 'high'
        if e != 'low' and (in_bar in (0, 4) or (driving and in_bar % 2 == 0)):
            place(bus, kick(), t, 0.22)
        if driving:                                                 # sixteenths between the eighths
            place(bus, hat(random), t + beat / 4, 0.04, -0.25)
        if e == 'high' or (e == 'mid' and in_bar % 2 == 1):
            place(bus, hat(random), t, 0.045 if e == 'mid' else 0.06, 0.25)
    for i, note in enumerate(st['chords'][0][1:]):
        place(bus, keys(note, timeline.seconds - last, 0.5), last + i * 0.05, 0.2, -0.35 + 0.35 * i)
    place(bus, bass(st['chords'][0][0], timeline.seconds - last), last, 0.3)
    for i, note in enumerate(st['chords'][0][1:]):
        place(bus, pad(note, timeline.seconds - last), last, 0.06, 0.35 - 0.35 * i)
    # phones cannot play the deepest part, and it would only take up headroom
    bus = signal.sosfilt(signal.butter(2, 55, 'high', fs=SR, output='sos'), bus, axis=0)
    bus *= envelope(len(bus), 0.4, 1.2)[:, None]
    if paced:
        curve = np.ones(len(bus))
        for s, e in zip(timeline.scenes, level):
            curve[int(s.start * SR):int((s.start + s.end_seconds) * SR)] = 10 ** (PACE[e]['level_db'] / 20)
        bus *= glide(curve)[:, None]
    return pauses(timeline, bus)


def glide(curve, seconds=0.15):
    """A gain curve with its steps smoothed into short ramps."""
    ramp = int(seconds * SR)
    total = np.concatenate(([0.0], np.cumsum(np.pad(curve, (ramp // 2, ramp - ramp // 2), mode='edge'))))
    return ((total[ramp:] - total[:-ramp]) / ramp)[:len(curve)]


def pauses(timeline, bus):
    """Lower or stop the music during the timeline's pauses."""
    for mode, depth in PAUSE_DEPTH.items():
        spans = [(s.start + s.pause[0], s.start + s.pause[0] + s.pause[1])
                 for s in timeline.scenes if s.pause and s.pause[2] == mode]
        if spans:
            bus *= duck(len(bus), spans, depth, before=0.12, after=0.25)[:, None]
    return bus


# ------------------------------------------------------------------ voices
def voice_pitch(who, setting=None):
    """A speaker's base MIDI note: the character's own setting, or one derived from the name."""
    if setting is not None:
        if isinstance(setting, bool) or not isinstance(setting, (int, float)) or not 36 <= setting <= 84:
            raise SoundError(f'{who}: voice_pitch must be a number from 36 to 84')
        return float(setting)
    return float(rng('voice', who).integers(53, 68))


def voice_pitches(settings, apart=4.0):
    """{name: base MIDI note} for the speakers, where `settings` holds each one's voice_pitch or None.
    Unset voices are spread as far from the others as possible. Returns (pitches, warnings about set ones)."""
    taken = {who: voice_pitch(who, s) for who, s in settings.items() if s is not None}
    chosen = dict(taken)
    for who in sorted(w for w, s in settings.items() if s is None):
        own = voice_pitch(who)
        options = [own] + [float(n) for n in range(50, 75)]
        # the speaker's own note if it is clear of the others, else the clearest note nearest to it
        chosen[who] = max(options, key=lambda n: (min([apart] + [abs(n - p) for p in chosen.values()]), -abs(n - own)))
    names = sorted(chosen)
    close = [f'{a} and {b} sound nearly alike ({abs(chosen[a] - chosen[b]):g} semitones apart); change a voice_pitch'
             for i, a in enumerate(names) for b in names[i + 1:] if abs(chosen[a] - chosen[b]) < 3]
    return chosen, close


def syllable(note, seconds, random, rough=0.0):
    """One beep with vowel colour: harmonics through two moving-formant bands, with a small glide."""
    t = clock(seconds)
    glide = random.uniform(-1.5, 1.5)
    f = hz(note + glide * (t / max(seconds, 1e-6) - 0.5))
    phase = 2 * math.pi * np.cumsum(f) / SR
    source = sum(np.sin(k * phase) / k for k in range(1, 12))
    f1, f2 = ((750, 1200), (500, 900), (450, 1900), (320, 2200), (350, 800))[int(random.integers(0, 5))]
    x = 0.45 * source + 2.0 * band(source, f1 * 0.75, f1 * 1.25) + 1.2 * band(source, f2 * 0.85, f2 * 1.15)
    if rough:                                                   # a growl: drive it and flutter it
        x = x / (np.max(np.abs(x)) + 1e-9)
        x = np.tanh(x * (1 + 4 * rough)) * (1 - 0.35 * rough * (0.5 + 0.5 * np.sin(2 * math.pi * 70 * t)))
    x = low(x, 4200)
    return x / (np.max(np.abs(x)) + 1e-9) * envelope(len(t), 0.012, 0.035)


def voices(timeline, pitches):
    """The stereo voice bus, and the (start, end) film times at which anyone is talking."""
    bus = silence(timeline)
    speakers = sorted({who for s in timeline.scenes for who in s.syllables})
    pans = {who: (0.0 if len(speakers) < 2 else -0.3 + 0.6 * i / (len(speakers) - 1)) for i, who in enumerate(speakers)}
    spans = []
    for s in timeline.scenes:
        for who, syls in s.syllables.items():
            for i, syl in enumerate(syls):
                random = rng('syllable', s.beat, who, i)
                x = syllable(pitches[who] + syl['pitch'], syl['d'], random, syl.get('rough', 0.0))
                place(bus, x, s.start + syl['t'], 0.35 * (0.6 + 0.4 * syl['open']), pans[who])
        spans += [(s.start + at, s.start + at + length) for _, at, length in s.speech]
    return bus, sorted(spans)


# ------------------------------------------------------------------ effects
def whoosh(seconds, f0, f1, random):
    n = len(clock(seconds))
    noise = random.standard_normal(n)
    out = np.zeros(n)
    block = 1024
    state = None
    for i in range(0, n, block):                        # a band that sweeps from f0 to f1
        centre = f0 + (f1 - f0) * i / n
        sos = signal.butter(2, [centre * 0.7, centre * 1.4], 'band', fs=SR, output='sos')
        if state is None:
            state = np.zeros((sos.shape[0], 2))
        out[i:i + block], state = signal.sosfilt(sos, noise[i:i + block], zi=state)
    return out * np.sin(math.pi * np.arange(n) / n) ** 2


def pop(pitch=1.0):
    t = clock(0.09)
    f = (520 - 1800 * t) * pitch
    return np.sin(2 * math.pi * np.cumsum(f) / SR) * np.exp(-t * 38) * envelope(len(t), 0.003, 0.02)


def shimmer(random):
    out = np.zeros(len(clock(0.5)))
    for i in range(5):
        t = clock(0.22)
        x = np.sin(2 * math.pi * random.uniform(1800, 3800) * t) * np.exp(-t * 16) * envelope(len(t), 0.004, 0.03)
        j = int(i * 0.055 * SR)
        out[j:j + len(x)] += x[:len(out) - j]
    return out


def effects(timeline, cues):
    """Quiet effects: one for each wipe, slide or iris, and a pop for each thing that appears.
    cues maps a beat number to the scene times at which something appears."""
    bus = silence(timeline)
    count = 0
    for s in timeline.scenes:
        random = rng('effect', s.beat)
        if s.transition == 'slide':
            place(bus, whoosh(s.transition_seconds, 500, 2200, random), s.start, 0.16)
            count += 1
        elif s.transition == 'wipe':
            place(bus, whoosh(s.transition_seconds, 2400, 700, random), s.start, 0.16)
            count += 1
        elif s.transition == 'iris':
            place(bus, shimmer(random), s.start, 0.07)
            count += 1
        previous = -1.0
        for i, at in enumerate(sorted(cues.get(s.beat, []))):
            if at - previous < 0.12 or at >= s.end_seconds:      # things arriving together make one sound
                continue
            previous = at
            place(bus, pop(1.0 + 0.12 * (i % 3)), s.start + at, 0.12)
            count += 1
    return bus, count


# ------------------------------------------------------------------ mix
def duck(n, spans, depth=0.5, before=0.15, after=0.35):
    """A gain curve that dips while anyone talks."""
    g = np.ones(n)
    for a, b in spans:
        i0, i1 = int(max(0, a - before) * SR), int(a * SR)
        j0, j1 = int(b * SR), int((b + after) * SR)
        for lo, hi, start, end in ((i0, i1, 1, depth), (i1, j0, depth, depth), (j0, j1, depth, 1)):
            part = g[lo:hi]                             # a view, so only the dip itself is touched
            np.minimum(part, np.linspace(start, end, max(0, hi - lo))[:len(part)], out=part)
    return g


def db(x):
    return 20 * math.log10(max(float(x), 1e-9))


def rms(x, spans=None):
    if spans is not None:
        parts = [x[int(a * SR):int(b * SR)] for a, b in spans]
        parts = [p for p in parts if len(p)]
        if not parts:
            return None
        x = np.concatenate(parts)
    return db(np.sqrt(np.mean(x ** 2))) if len(x) else None


def mix(bed, voice, fx, spans, margin=13.0, ceiling=-1.5, extra=None):
    """Duck the music under speech, set it `margin` dB below the voices while they talk, and keep peaks
    under `ceiling` dBFS. Returns the stereo mix and what was measured."""
    ducked = bed * duck(len(bed), spans)[:, None]
    music_gain = 1.0
    if spans:
        # voiced stretches only: gaps between syllables would make the voice read quieter than it sounds
        v, m = rms(voice, spans), rms(ducked, spans)
        if v is not None and m is not None and m > -120:
            music_gain = 10 ** ((v - margin - m) / 20)
    bed_part = ducked * music_gain
    total = bed_part + voice + fx
    if extra is not None:
        total = total + extra * music_gain           # placed clips keep their level against the music
    peak = np.max(np.abs(total))
    gain = 10 ** (ceiling / 20) / peak if peak > 0 else 1.0
    total = total * gain
    measured = dict(peak_dbfs=round(db(np.max(np.abs(total))), 2), rms_dbfs=round(rms(total), 2),
                    voice_over_music_db=None, speaking_seconds=round(sum(b - a for a, b in spans), 2))
    if spans:
        measured['voice_over_music_db'] = round(rms(voice, spans) - rms(bed_part, spans), 2)
    return total, measured


def pcm(wave_reader):
    """The frames of a 16-bit stereo WAV opened with `wave`, as floats."""
    data = np.frombuffer(wave_reader.readframes(wave_reader.getnframes()), dtype='<i2')
    return data.reshape(-1, 2).astype(float) / 32767


def peak_to(x, level_db):
    """x scaled so its loudest sample sits at `level_db` dBFS."""
    return x * (10 ** (level_db / 20) / max(np.abs(x).max(), 1e-9))


def save(path, stereo):
    """16-bit stereo WAV. Refuses to overwrite."""
    data = (np.clip(stereo, -1, 1) * 32767).astype('<i2')
    with open(path, 'xb') as fh, wave.open(fh, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
