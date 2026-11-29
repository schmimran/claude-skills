"""Who is talking when, syllable by syllable, and when eyes blink.

Standard library only. Mouths and voices read this one schedule, so the two cannot drift.
Everything is derived from names and times, so the same timeline always gives the same performance.
"""
import hashlib
import math
import random

BLINK_SECONDS = 0.14


def _random(*parts):
    seed = hashlib.sha256('|'.join(map(str, parts)).encode('utf-8')).digest()
    return random.Random(seed)


def syllables(beat, who, at, seconds, size=1.0):
    """One utterance as [dict(t, d, open, pitch)]: scene seconds, length, mouth opening 0-1, semitones.
    Syllables run almost without gaps, about eleven a second; `size` stretches or shortens them."""
    rng = _random('speech', beat, who, at)
    out, t, end = [], at, at + seconds
    pitch = 0.0
    while end - t >= 0.05:
        d = min(rng.uniform(0.065, 0.095) * size, end - t)
        pitch = max(-5.0, min(6.0, pitch * 0.6 + rng.uniform(-3.0, 3.5)))
        out.append(dict(t=round(t, 4), d=round(d, 4), open=round(rng.uniform(0.45, 1.0), 3), pitch=round(pitch, 2)))
        t += d + rng.uniform(0.0, 0.012)       # no breaths: gaps read as stalling
    return out


def openness(schedule, t):
    """Mouth opening, 0 to 1, at t: each syllable opens and closes once."""
    for s in schedule:
        if s['t'] <= t < s['t'] + s['d']:
            return s['open'] * math.sin(math.pi * (t - s['t']) / s['d']) ** 0.6
    return 0.0


def blink(who, t):
    """1 while the eyes are shut. Each character blinks on its own uneven rhythm; t is seconds into the film."""
    rng = _random('blink', who)
    period, offset = rng.uniform(3.1, 4.4), rng.uniform(0.0, 3.0)
    cycle = int((t + offset) // period)
    jitter = _random('blink', who, cycle).uniform(0.2, period - 0.4)
    return 1.0 if 0 <= (t + offset) % period - jitter < BLINK_SECONDS else 0.0
