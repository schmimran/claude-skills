#!/usr/bin/env python3
"""Measure a video and pull stills from it (stdlib + the ffmpeg/ffprobe binaries).

    video_frames.py probe <file>                         duration, size, fps, orientation, has_audio as JSON
    video_frames.py frames <file> --out <dir> [--count N] [--width W]
                                                         N evenly spaced stills (first and last included) and a contact sheet
    video_frames.py still <file> --at SECONDS --out <new .png> [--crop X,Y,W,H]
                                                         one full-resolution still, or a crop of it (a logo, a character)

Never writes next to the video: stills go only into --out. Exit code 3 means ffmpeg or ffprobe is not installed.
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys

EXTRA_PATHS = ['/opt/homebrew/bin', '/usr/local/bin']


class Fail(Exception):
    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.code = code


def tool(name):
    p = shutil.which(name)
    if not p:
        for d in EXTRA_PATHS:
            c = os.path.join(d, name)
            if os.path.isfile(c) and os.access(c, os.X_OK):
                p = c
                break
    if not p:
        raise Fail(f'{name} is not installed; video artifacts cannot be read', 3)
    return p


def rate(s):
    try:
        a, _, b = (s or '0/1').partition('/')
        return round(float(a) / float(b or 1), 3) if float(b or 1) else 0.0
    except ValueError:
        return 0.0


def probe(path):
    if not os.path.isfile(path):
        raise Fail(f'{path} is not a file')
    p = subprocess.run([tool('ffprobe'), '-v', 'error', '-print_format', 'json', '-show_format', '-show_streams', path],
                       capture_output=True, text=True)
    if p.returncode != 0:
        raise Fail(f'ffprobe could not read {path}: {p.stderr.strip()[:300]}')
    data = json.loads(p.stdout)
    streams = data.get('streams', [])
    v = next((s for s in streams if s.get('codec_type') == 'video'), None)
    if v is None:
        raise Fail(f'{path} has no video stream')
    a = next((s for s in streams if s.get('codec_type') == 'audio'), None)
    w, h = int(v.get('width', 0)), int(v.get('height', 0))
    rot = 0
    for sd in v.get('side_data_list', []) or []:
        if 'rotation' in sd:
            rot = int(sd['rotation'])
    if abs(rot) % 180 == 90:
        w, h = h, w
    dur = float(data.get('format', {}).get('duration') or v.get('duration') or 0)
    orient = 'square' if w == h else ('landscape' if w > h else 'portrait')
    return dict(file=os.path.abspath(path), duration_seconds=round(dur, 2), width=w, height=h, orientation=orient,
                fps=rate(v.get('avg_frame_rate') or v.get('r_frame_rate')), video_codec=v.get('codec_name'),
                has_audio=a is not None, audio_codec=a.get('codec_name') if a else None,
                size_bytes=os.path.getsize(path))


def frames(path, out, count=12, width=960):
    info = probe(path)
    dur = info['duration_seconds']
    if dur <= 0:
        raise Fail(f'{path} reports no duration')
    count = max(2, min(60, count))
    os.makedirs(out, exist_ok=True)
    if any(f.startswith('frame_') or f == 'sheet.jpg' for f in os.listdir(out)):
        raise Fail(f'{out} already holds frames; use an empty folder')
    first, last = min(0.2, dur * 0.05), max(dur - 0.25, dur * 0.95)
    times = [round(first + (last - first) * i / (count - 1), 2) for i in range(count)]
    ff = tool('ffmpeg')
    made = []
    for i, t in enumerate(times, 1):
        fn = os.path.join(out, f'frame_{i:02d}.jpg')
        p = subprocess.run([ff, '-y', '-loglevel', 'error', '-ss', f'{t}', '-i', path, '-frames:v', '1',
                            '-vf', f"scale='min({width},iw)':-2", '-q:v', '3', fn], capture_output=True, text=True)
        if p.returncode == 0 and os.path.isfile(fn) and os.path.getsize(fn) > 0:
            made.append(dict(file=fn, time_seconds=t))
    if not made:
        raise Fail(f'ffmpeg pulled no frames from {path}')
    sheet = None
    if len(made) == len(times):
        cols = 6 if info['orientation'] == 'portrait' else 4
        rows = math.ceil(len(made) / cols)
        tile_w = 320 if info['orientation'] == 'portrait' else 480
        sp = os.path.join(out, 'sheet.jpg')
        p = subprocess.run([ff, '-y', '-loglevel', 'error', '-start_number', '1', '-i', os.path.join(out, 'frame_%02d.jpg'),
                            '-vf', f'scale={tile_w}:-2,tile={cols}x{rows}:padding=6:margin=6', '-frames:v', '1', '-q:v', '3', sp],
                           capture_output=True, text=True)
        if p.returncode == 0 and os.path.isfile(sp):
            sheet = sp
    return dict(video=info, frames=made, sheet=sheet,
                note='Frames show picture only. Sound cannot be judged from them.')


def still(path, at, out, crop=None):
    info = probe(path)
    dur = info['duration_seconds']
    if not 0 <= at < dur:
        raise Fail(f'--at must be between 0 and {dur} seconds')
    if not out.lower().endswith('.png'):
        raise Fail('--out must be a .png file')
    if os.path.exists(out):
        raise Fail(f'refusing to overwrite {out}')
    vf = []
    if crop:
        try:
            x, y, w, h = (int(n) for n in crop.split(','))
        except ValueError:
            raise Fail('--crop is X,Y,W,H in whole pixels')
        if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > info['width'] or y + h > info['height']:
            raise Fail(f'--crop must sit inside the {info["width"]}x{info["height"]} picture')
        vf = ['-vf', f'format=rgb24,crop={w}:{h}:{x}:{y}']
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    p = subprocess.run([tool('ffmpeg'), '-n', '-loglevel', 'error', '-ss', f'{at}', '-i', path, '-frames:v', '1', *vf, out],
                       capture_output=True, text=True)
    if p.returncode != 0 or not os.path.isfile(out) or os.path.getsize(out) == 0:
        raise Fail(f'ffmpeg pulled no still from {path} at {at}s: {p.stderr.strip()[:300]}')
    return dict(file=os.path.abspath(out), source=info['file'], time_seconds=at, crop=crop,
                note='Taken from compressed video: reference quality, colours approximate.')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('probe'); p.add_argument('file')
    p = sub.add_parser('frames'); p.add_argument('file'); p.add_argument('--out', required=True)
    p.add_argument('--count', type=int, default=12); p.add_argument('--width', type=int, default=960)
    p = sub.add_parser('still'); p.add_argument('file'); p.add_argument('--at', type=float, required=True)
    p.add_argument('--out', required=True); p.add_argument('--crop')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'probe':
            out = probe(a.file)
        elif a.cmd == 'frames':
            out = frames(a.file, a.out, a.count, a.width)
        else:
            out = still(a.file, a.at, a.out, a.crop)
    except Fail as e:
        print(json.dumps(dict(error=str(e))), file=sys.stderr)
        return e.code
    print(json.dumps(out, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
