#!/usr/bin/env python3
"""Tests for scripts/video_frames.py. Needs ffmpeg and ffprobe; skips (exit 0) when they are absent.

    python3 -B tests/check_video_frames.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), 'scripts', 'video_frames.py')
FAILS = []


def find(name):
    return shutil.which(name) or next((os.path.join(d, name) for d in ('/opt/homebrew/bin', '/usr/local/bin')
                                       if os.path.isfile(os.path.join(d, name))), None)


def run(*args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    p = subprocess.run([sys.executable, '-B', TOOL, *args], capture_output=True, text=True, env=env)
    return p.returncode, (json.loads(p.stdout) if p.stdout.strip() else None), p.stderr


def check(name, cond, detail=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{detail}]' if detail and not cond else ''))
    if not cond:
        FAILS.append(name)


FF = find('ffmpeg')
if not FF or not find('ffprobe'):
    print('SKIP: ffmpeg/ffprobe not installed; video_frames.py is not tested')
    sys.exit(0)

with tempfile.TemporaryDirectory() as tmp:
    def clip(name, size, audio):
        out = os.path.join(tmp, name)
        cmd = [FF, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', f'testsrc=duration=3:size={size}:rate=30']
        if audio:
            cmd += ['-f', 'lavfi', '-i', 'sine=frequency=440:duration=3']
        cmd += ['-pix_fmt', 'yuv420p', '-shortest', out]
        subprocess.check_call(cmd)
        return out

    land = clip('land.mp4', '640x360', True)
    port = clip('port.mp4', '360x640', False)

    rc, out, err = run('probe', land)
    check('probe: landscape clip', rc == 0 and out['orientation'] == 'landscape' and (out['width'], out['height']) == (640, 360), err)
    check('probe: duration and fps', rc == 0 and abs(out['duration_seconds'] - 3.0) < 0.2 and abs(out['fps'] - 30) < 0.5, str(out))
    check('probe: audio detected', rc == 0 and out['has_audio'] is True)
    rc, out, _ = run('probe', port)
    check('probe: portrait clip without audio', rc == 0 and out['orientation'] == 'portrait' and out['has_audio'] is False)

    before = sorted(os.listdir(tmp))
    fdir = os.path.join(tmp, 'frames')
    rc, out, err = run('frames', land, '--out', fdir, '--count', '6')
    check('frames: six stills', rc == 0 and len(out['frames']) == 6 and all(os.path.getsize(f['file']) > 0 for f in out['frames']), err)
    check('frames: first near the start, last near the end', rc == 0 and out['frames'][0]['time_seconds'] < 0.3 and out['frames'][-1]['time_seconds'] > 2.6)
    check('frames: contact sheet', rc == 0 and out['sheet'] and os.path.getsize(out['sheet']) > 0)
    check('frames: nothing written beside the video', sorted(os.listdir(tmp)) == sorted(before + ['frames']))
    rc, _, err = run('frames', land, '--out', fdir)
    check('frames: refuses a folder that already holds frames', rc == 2 and 'already holds' in err)

    shot = os.path.join(tmp, 'shots', 'full.png')
    rc, out, err = run('still', land, '--at', '1', '--out', shot)
    check('still: full-resolution png', rc == 0 and os.path.getsize(shot) > 0, err)
    rc, _, err = run('still', land, '--at', '1', '--out', shot)
    check('still: refuses to overwrite', rc == 2 and 'overwrite' in err)
    crop = os.path.join(tmp, 'shots', 'crop.png')
    rc, out, err = run('still', land, '--at', '1', '--out', crop, '--crop', '10,20,101,51')
    size = None
    if rc == 0:
        with open(crop, 'rb') as fh:
            head = fh.read(24)
        size = (int.from_bytes(head[16:20], 'big'), int.from_bytes(head[20:24], 'big'))
    check('still: crop has the asked size', size == (101, 51), f'{size} {err}')
    for bad in ('600,0,100,50', '0,0,0,10', 'a,b,c,d'):
        rc, _, _ = run('still', land, '--at', '1', '--out', os.path.join(tmp, 'shots', 'bad.png'), '--crop', bad)
        check(f'still: refuses crop {bad}', rc == 2)
    rc, _, _ = run('still', land, '--at', '9', '--out', os.path.join(tmp, 'shots', 'late.png'))
    check('still: refuses a time past the end', rc == 2)

    txt = os.path.join(tmp, 'notes.mp4')
    open(txt, 'w').write('not a video')
    rc, _, _ = run('probe', txt)
    check('probe: refuses a file that is not a video', rc == 2)
    rc, _, _ = run('probe', os.path.join(tmp, 'missing.mp4'))
    check('probe: refuses a missing file', rc == 2)

print(f'\n{"PASS" if not FAILS else "FAIL: " + ", ".join(FAILS)}')
sys.exit(1 if FAILS else 0)
