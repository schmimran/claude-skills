"""The brand's own audio: clips copied into the workspace, laid as a music bed or placed on beats, with
levels balanced to each other. Needs numpy.

Clips are added with `workspace.py add-clip`, which writes config/assets/audio/<id>.wav (16-bit stereo,
48 kHz) and records it in config/assets/audio/clips.json.
"""
import hashlib
import io
import json
import math
import os
import wave

import numpy as np

from . import sound as S
from .timeline import PACE

LOOP_FADE = 0.05


def clips(workspace):
    """Clip id to its record. Empty when the workspace has none."""
    path = os.path.join(workspace, 'config', 'assets', 'audio', 'clips.json')
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding='utf-8') as fh:
            return {c['id']: c for c in json.load(fh)['clips']}
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise S.SoundError(f'config/assets/audio/clips.json is not usable: {e}')


def clip_path(workspace, cid):
    if os.path.basename(cid) != cid:
        raise S.SoundError(f'not a clip name: {cid!r}')
    return os.path.join(workspace, 'config', 'assets', 'audio', f'{cid}.wav')


def lay(bus, x, start, gain_db=0.0):
    """Add the stereo clip x to the bus at `start` seconds, faded out if the film ends first.
    Returns whether it was cut short."""
    i = int(round(start * S.SR))
    if i >= len(bus):
        raise S.SoundError('starts after the film ends')
    part = x[:len(bus) - i] * 10 ** (gain_db / 20)
    cut = len(part) < len(x)
    if cut:
        part *= S.envelope(len(part), 0.0, 0.2)[:, None]
    bus[i:i + len(part)] += part
    return cut


def read(workspace, found, cid):
    """A clip as float stereo, after checking it is the file that was added."""
    if cid not in found:
        raise S.SoundError(f'no audio clip named {cid!r}; the workspace has: {", ".join(found) or "none"}')
    path = clip_path(workspace, cid)
    try:
        with open(path, 'rb') as fh:
            raw = fh.read()
        if hashlib.sha256(raw).hexdigest() != found[cid].get('sha256'):
            raise S.SoundError(f'clip {cid!r} has changed since it was added; add it again under a new name')
        with wave.open(io.BytesIO(raw)) as w:
            if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (2, 2, S.SR):
                raise S.SoundError(f'clip {cid!r} is not 16-bit stereo at {S.SR} Hz; add it with workspace.py add-clip')
            data = S.pcm(w)
    except (OSError, EOFError, wave.Error) as e:
        raise S.SoundError(f'cannot read clip {cid!r}: {e}')
    if len(data) < S.SR // 20:
        raise S.SoundError(f'clip {cid!r} is shorter than 0.05 s')
    return data


def loud_db(x):
    """Level of the parts that are actually sounding, in dB; None for silence."""
    if not len(x):
        return None
    w = S.SR // 10
    power = np.array([np.mean(x[i:i + w] ** 2) for i in range(0, len(x), w)])
    sounding = power[power > 1e-5]                                    # above about -50 dB
    return 10 * math.log10(float(sounding.mean())) if len(sounding) else None


def loop(x, n):
    """x repeated to n samples, each repeat crossfaded into the last."""
    if len(x) >= n:
        return x[:n].copy()
    fade = min(int(LOOP_FADE * S.SR), len(x) // 4)
    ramp = np.linspace(0, 1, fade)[:, None]
    out = np.zeros((n, 2))
    start = 0
    while start < n:
        part = x[:n - start].copy()
        if start:
            part[:fade] *= ramp[:len(part[:fade])]
        done = start + len(part) >= n
        if not done:
            part[len(part) - fade:] *= ramp[::-1]
        out[start:start + len(part)] += part
        if done:                                    # another repeat would double the tail
            break
        start += len(x) - fade
    return out


def bed(timeline, x, wanted=None):
    """A supplied theme as the music under the whole film. Each scene is brought to a level that follows
    its energy, without lifting passages the theme itself drops. Returns (stereo bed, changes made)."""
    out = loop(x, len(S.silence(timeline)))
    level = S.energies(timeline, wanted)
    paced = timeline.paced
    spans = [(int(s.start * S.SR), int((s.start + s.end_seconds) * S.SR)) for s in timeline.scenes]
    found = [loud_db(out[a:b]) for a, b in spans]
    heard = [v for v in found if v is not None]
    curve = np.ones(len(out))
    changes = []
    if heard:
        middle = float(np.median(heard))
        for s, e, (a, b), now in zip(timeline.scenes, level, spans, found):
            if now is None or now < middle - 18:                      # a deliberate drop in the theme
                continue
            target = middle + (PACE[e]['level_db'] - PACE['mid']['level_db'] if paced else 0.0)
            gain = max(-12.0, min(6.0, target - now))
            if abs(gain) >= 1.5:
                curve[a:b] = 10 ** (gain / 20)
                changes.append(dict(beat=s.beat, gain_db=round(gain, 1)))
    out *= S.glide(curve)[:, None]
    out *= S.envelope(len(out), 0.02, 1.0)[:, None]
    return S.pauses(timeline, out), changes


def place(timeline, workspace, found, placements, music, over_db=3.0):
    """Clips on their beats, each levelled to sit `over_db` above the music, then adjusted by its gain_db.
    Returns (stereo bus, what was placed)."""
    bus = S.silence(timeline)
    scenes = {s.beat: s for s in timeline.scenes}
    base = loud_db(music)
    report = []
    for p in placements:
        if p['beat'] not in scenes:
            raise S.SoundError(f'clip {p["clip"]!r} is placed on beat {p["beat"]}, which the timeline lacks')
        x = read(workspace, found, p['clip'])
        start = scenes[p['beat']].start + p['at']
        own = loud_db(x)
        auto = 0.0 if own is None or base is None else max(-18.0, min(18.0, base + over_db - own))
        gain = auto + p['gain_db']
        try:
            cut = lay(bus, x, start, gain)
        except S.SoundError as e:
            raise S.SoundError(f'clip {p["clip"]!r} {e}')
        report.append(dict(clip=p['clip'], beat=p['beat'], at=p['at'], starts=round(start, 3),
                           seconds=round(len(x) / S.SR, 3), gain_db=round(gain, 1), cut_short=cut))
    return bus, report
