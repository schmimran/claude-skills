#!/usr/bin/env python3
"""Estimate how an existing video sounds and moves: tempo, level over time, full stops, picture changes,
camera moves, caption timing. Run with the plugin's Python environment (numpy, scipy) and ffmpeg.

    analyse.py <video> --out <new or empty folder>

Writes analysis.json and half-second contact sheets (sheet-NN.jpg, 4 across and 6 down, so sheet N starts
at (N-1) x 12 s and each frame is 0.5 s after the one before). Never writes next to the video.

Everything here is an estimate from signal measurements, to be looked at and confirmed by a person.
It cannot tell music from speech or effects, name a transition, or say what a gesture means.
Exit code 2 is a refusal; 3 means a package or ffmpeg is missing.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import video_frames as VF                           # noqa: E402

try:
    import numpy as np
    from scipy import signal
except ImportError as e:
    print(json.dumps(dict(error=f'analysis packages are missing in this Python ({e}). See references/engine-guide.md')), file=sys.stderr)
    sys.exit(3)

RATE, FPS, W, H = 22050, 10, 320, 180
HOP = 256


def run(cmd):
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode:
        raise VF.Fail(f'ffmpeg failed: {p.stderr.decode(errors="replace")[-400:]}')


def runs(flags, step, least):
    """(start, length) of each stretch of True lasting at least `least` seconds."""
    out, i = [], 0
    while i < len(flags):
        if flags[i]:
            j = i
            while j < len(flags) and flags[j]:
                j += 1
            if (j - i) * step >= least - 1e-9:
                out.append((round(i * step, 2), round((j - i) * step, 2)))
            i = j
        else:
            i += 1
    return out


def onset_strength(audio):
    _, _, z = signal.stft(audio, RATE, nperseg=1024, noverlap=1024 - HOP, boundary=None, padded=False)
    loud = np.log1p(50 * np.abs(z))
    flux = np.maximum(0, np.diff(loud, axis=1)).sum(0)
    window = max(1, int(RATE / HOP))
    return np.maximum(0, flux - np.convolve(flux, np.ones(window) / window, 'same'))


def tempo_of(flux):
    """Best beats a minute between 70 and 170 for a stretch, or None when nothing repeats."""
    rate = RATE / HOP
    x = flux - flux.mean()
    if len(x) < rate * 4 or not np.any(x):
        return None
    ac = signal.correlate(x, x, 'full')[len(x) - 1:]
    if ac[0] <= 0:
        return None
    lags = np.arange(int(rate * 60 / 170), int(np.ceil(rate * 60 / 70)) + 1)
    score = np.array([ac[l] + (0.5 * ac[2 * l] if 2 * l < len(ac) else 0) for l in lags])
    i = int(np.argmax(score))
    if score[i] < 0.12 * ac[0]:
        return None
    lag = float(lags[i])
    if 0 < i < len(score) - 1:
        a, b, c = score[i - 1:i + 2]
        if a - 2 * b + c:
            lag += 0.5 * (a - c) / (a - 2 * b + c)
    return round(60 * rate / lag, 1)


def sound(audio):
    seconds = len(audio) / RATE
    flux = onset_strength(audio)
    window = int(RATE / HOP * 12)
    found = []
    for i in range(0, max(1, len(flux) - window // 2), window):
        found.append(dict(start=round(i * HOP / RATE, 1), bpm=tempo_of(flux[i:i + window])))
    values = [f['bpm'] for f in found if f['bpm']]
    best, support = None, 0
    for v in values:
        near = [u for u in values if abs(u - v) <= 0.04 * v]
        if len(near) > support:
            best, support = round(float(np.median(near)), 1), len(near)
    peaks, _ = signal.find_peaks(flux, height=np.percentile(flux, 85) if len(flux) else 0, distance=6)
    step = int(RATE * 0.1)
    level = np.array([20 * np.log10(np.sqrt(np.mean(audio[i:i + step] ** 2)) + 1e-9)
                      for i in range(0, max(1, len(audio) - step), step)])
    per2 = [dict(start=i / 10, db=round(float(np.median(level[i:i + 20])), 1),
                 onsets_a_second=round(float(np.sum((peaks * HOP / RATE >= i / 10) & (peaks * HOP / RATE < i / 10 + 2))) / 2, 1))
            for i in range(0, len(level), 20)]
    stops = [dict(start=a, seconds=n) for a, n in runs(level < -45, 0.1, 0.3) if a > 0.5 and a + n < seconds - 0.5]
    smooth = np.convolve(np.maximum(level, -60), np.ones(5) / 5, 'same')
    jumps = []
    for i in range(5, len(smooth) - 5):
        change = smooth[i + 5] - smooth[i - 5]
        if abs(change) >= 8 and (not jumps or i / 10 - jumps[-1]['at'] > 1.5):
            jumps.append(dict(at=round(i / 10, 1), db=round(float(change))))
    return dict(tempo=dict(bpm=best, stretches_agreeing=support, stretches=len(found), by_stretch=found,
                           note='unreliable' if support < 2 or support < len(found) / 2 else 'agrees across the stretches counted'),
                level_every_2s=per2, full_stops=stops, sharp_level_changes=jumps)


WINDOW = np.outer(np.hanning(H // 2), np.hanning(W // 2))


def spectrum(patch):
    return np.fft.rfft2((patch - patch.mean()) * WINDOW)


def shift(a, b):
    """How far the patch moved between two spectra, and how clearly."""
    r = a * np.conj(b)
    r /= np.abs(r) + 1e-9
    c = np.fft.irfft2(r, s=WINDOW.shape)
    at = np.unravel_index(np.argmax(c), c.shape)
    d = [x - n if x > n // 2 else x for x, n in zip(at, c.shape)]
    return np.array([-d[1], -d[0]], float), float(c.max())


def picture(v):
    seconds = len(v) / FPS
    changed = np.array([(np.abs(v[i + 1] - v[i]) > 14).mean() for i in range(len(v) - 1)])
    cuts = []
    for i, x in enumerate(changed):
        if x > 0.30 and (not cuts or (i + 1) / FPS - cuts[-1] > 0.8):
            cuts.append(round((i + 1) / FPS, 1))
    lengths = np.diff([0.0] + cuts + [seconds])
    quarters = [(slice(0, H // 2), slice(0, W // 2), (-1, -1)), (slice(0, H // 2), slice(W // 2, W), (1, -1)),
                (slice(H // 2, H), slice(0, W // 2), (-1, 1)), (slice(H // 2, H), slice(W // 2, W), (1, 1))]
    kinds, recent = [], []
    for i in range(len(v)):
        recent.append([spectrum(v[i][ys, xs]) for ys, xs, _ in quarters])
        if len(recent) < 4:
            continue
        earlier, later = recent.pop(0), recent[-1]
        moved = []
        for q, (_, _, away) in enumerate(quarters):
            s, strength = shift(earlier[q], later[q])
            if strength > 0.08:
                moved.append((s, away))
        kind = None
        if sum(np.abs(s).max() >= 1 for s, _ in moved) >= 3:
            all_ = np.array([s for s, _ in moved])
            mean = all_.mean(0)
            outward = np.mean([np.dot(s - mean, np.array(away) / 1.414) for s, away in moved])
            if abs(outward) >= 0.7:
                kind = 'push-in' if outward > 0 else 'pull-out'
            elif np.linalg.norm(mean) >= 1 and np.abs(all_ - mean).max() <= 1.5:
                kind = 'pan or shake'
        kinds.append(kind)
    camera = [dict(kind=k, start=a, seconds=n) for k in ('push-in', 'pull-out', 'pan or shake')
              for a, n in runs([x == k for x in kinds], 1 / FPS, 0.5)]
    # captions: a dark bar with light text near the bottom middle
    band = v[:, int(H * 0.82):int(H * 0.98), int(W * 0.18):int(W * 0.82)]
    light, dark = (band > 235).mean((1, 2)), (band < 45).mean((1, 2))
    shown = (dark > 0.15) & (dark < 0.9) & (light > 0.01)
    captions = []
    for i in range(1, len(v)):
        if shown[i] and (not shown[i - 1] or (np.abs(band[i] - band[i - 1]) > 60).mean() > 0.04):
            if not captions or i / FPS - captions[-1] > 0.8:
                captions.append(round(i / FPS, 1))
    gaps = np.diff(captions)
    return dict(picture_changes=cuts, between_changes_median_s=round(float(np.median(lengths)), 1),
                moving_share=round(float((changed > 0.002).mean()), 2),
                changed_percent_every_2s=[round(float(changed[i:i + 2 * FPS].mean()) * 100, 1) for i in range(0, len(changed), 2 * FPS)],
                camera=camera,
                captions=dict(starts=captions, between_median_s=round(float(np.median(gaps)), 1) if len(gaps) else None,
                              note='finds only dark caption bars with light text near the bottom'))


def analyse(video, out):
    video = os.path.realpath(video)
    if not os.path.isfile(video):
        raise VF.Fail(f'{video} is not a file')
    out = os.path.abspath(out)
    if os.path.exists(out) and (not os.path.isdir(out) or os.listdir(out)):
        raise VF.Fail(f'{out} must be a new or empty folder')
    if os.path.dirname(video) == out:
        raise VF.Fail('--out must not be the folder the video is in')
    ffmpeg = VF.tool('ffmpeg')
    probe = VF.probe(video)
    if probe['duration_seconds'] > 600:
        raise VF.Fail('videos over ten minutes are not analysed')
    os.makedirs(out, exist_ok=True)
    base = [ffmpeg, '-nostdin', '-n', '-loglevel', 'error', '-i', video]
    result = dict(file=video, probe=probe, estimates=True)
    with tempfile.TemporaryDirectory() as tmp:
        gray, raw = os.path.join(tmp, 'v.gray'), os.path.join(tmp, 'a.f32')
        outputs = ['-map', '0:v:0', '-vf', f'fps={FPS},scale={W}:{H},format=gray', '-f', 'rawvideo', gray,
                   '-map', '0:v:0', '-vf', 'fps=2,scale=320:-2,tile=4x6:padding=4:color=yellow', os.path.join(out, 'sheet-%02d.jpg')]
        if probe['has_audio']:
            outputs += ['-map', '0:a:0', '-ac', '1', '-ar', str(RATE), '-f', 'f32le', raw]
        run(base + outputs)                                 # one decode for all three
        frames = np.fromfile(gray, dtype=np.uint8).reshape(-1, H, W).astype(np.int16)
        if len(frames) < FPS:
            raise VF.Fail('the video is too short to analyse')
        result['picture'] = picture(frames)
        audio = np.fromfile(raw, dtype='<f4') if probe['has_audio'] and os.path.exists(raw) else []
        result['sound'] = sound(audio) if len(audio) >= RATE else None       # under a second says nothing
    result['sheets'] = sorted(n for n in os.listdir(out) if n.endswith('.jpg'))
    with open(os.path.join(out, 'analysis.json'), 'x', encoding='utf-8') as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
        fh.write('\n')
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('video')
    ap.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    try:
        result = analyse(a.video, a.out)
    except VF.Fail as e:
        print(json.dumps(dict(error=str(e)), ensure_ascii=False), file=sys.stderr)
        return e.code
    s = result['sound']
    print(json.dumps(dict(report=os.path.join(os.path.abspath(a.out), 'analysis.json'), sheets=result['sheets'],
                          tempo=s and s['tempo']['bpm'], tempo_note=s and s['tempo']['note'],
                          full_stops=s and s['full_stops'], picture_changes=len(result['picture']['picture_changes']),
                          camera=len(result['picture']['camera'])), indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
