#!/usr/bin/env python3
"""Tests for scripts/analyse.py on a made-up clip: a 120-a-minute click with one silence, and two cuts.

    ~/.schmimzab/venv/bin/python -B tests/check_analyse.py

Skips (exit 0) without numpy/scipy or ffmpeg.
"""
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import wave

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), 'scripts', 'analyse.py')
FAILS = []


def check(name, cond, detail=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{detail}]' if detail and not cond else ''))
    if not cond:
        FAILS.append(name)


def finish():
    print(f'\n{"PASS" if not FAILS else "FAIL: " + ", ".join(FAILS)}')
    sys.exit(1 if FAILS else 0)


try:
    import numpy                                    # noqa: F401
    import scipy                                    # noqa: F401
except ImportError as e:
    print(f'SKIP: {e}')
    finish()
if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
    print('SKIP: ffmpeg/ffprobe not installed')
    finish()


def run(*args):
    p = subprocess.run([sys.executable, '-B', TOOL, *args], capture_output=True, text=True)
    return p.returncode, (json.loads(p.stdout) if p.stdout.strip() else None), p.stderr


with tempfile.TemporaryDirectory() as tmp:
    sound = os.path.join(tmp, 'click.wav')
    with wave.open(sound, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        data = []
        for i in range(36 * 22050):
            t = i / 22050
            if 26 <= t < 27.2:
                v = 0.0
            else:
                v = 0.6 * math.exp(-(t % 0.5) * 40) * math.sin(2 * math.pi * 600 * t) + 0.03 * math.sin(2 * math.pi * 220 * t)
            data.append(struct.pack('<h', int(30000 * v)))
        w.writeframes(b''.join(data))
    video = os.path.join(tmp, 'clip.mp4')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'color=c=red:s=320x180:d=12', '-f', 'lavfi', '-i',
                    'color=c=blue:s=320x180:d=12', '-f', 'lavfi', '-i', 'color=c=white:s=320x180:d=12', '-i', sound,
                    '-filter_complex', '[0][1][2]concat=n=3:v=1:a=0[v]', '-map', '[v]', '-map', '3:a', '-pix_fmt', 'yuv420p',
                    video], check=True)
    before = os.listdir(tmp)
    out = os.path.join(tmp, 'report')
    rc, got, err = run(video, '--out', out)
    check('analyse: runs', rc == 0, err)
    if rc == 0:
        check('analyse: finds the tempo', got['tempo'] and abs(got['tempo'] - 120) < 3, str(got['tempo']))
        check('analyse: finds the full stop', len(got['full_stops']) == 1 and abs(got['full_stops'][0]['start'] - 26) < 0.3, str(got['full_stops']))
        report = json.load(open(os.path.join(out, 'analysis.json')))
        cuts = report['picture']['picture_changes']
        check('analyse: finds the cuts', len(cuts) == 2 and abs(cuts[0] - 12) < 0.3 and abs(cuts[1] - 24) < 0.3, str(cuts))
        check('analyse: half-second sheets', got['sheets'] == ['sheet-01.jpg', 'sheet-02.jpg', 'sheet-03.jpg'], str(got['sheets']))
        check('analyse: says these are estimates', report['estimates'] is True)
    check('analyse: writes only into its folder', sorted(os.listdir(tmp)) == sorted(before + ['report']))
    rc, _, err = run(video, '--out', out)
    check('analyse: never overwrites', rc == 2 and 'empty folder' in err, err)
    rc, _, err = run(os.path.join(tmp, 'none.mp4'), '--out', os.path.join(tmp, 'x'))
    check('analyse: refuses a missing video', rc == 2, err)

# ---------------------------------------------------------------- confirming what was found
WS = os.path.join(os.path.dirname(HERE), 'scripts', 'workspace.py')


def ws_tool(*args):
    p = subprocess.run([sys.executable, '-B', WS, *args], capture_output=True, text=True)
    return p.returncode, (json.loads(p.stdout) if p.stdout.strip() else None), p.stderr


with tempfile.TemporaryDirectory() as tmp:
    ws = os.path.join(tmp, 'brand')
    ws_tool('init', ws, '--brand', 'Example Works')
    ws_tool('new-video', ws, 'demo', '--date', '2026-01-31')
    brand = lambda: json.load(open(os.path.join(ws, 'config', 'brand.json')))
    for key, value in (('energy', '"high"'), ('transitions.wipe', '{"angle": 45, "band": 200}'), ('motion.arrivals', '"pop"'), ('sound.speaker', '"Samantha"')):
        rc, _, err = ws_tool('observe', ws, key, '--value', value, '--source', 'test clip, estimate')
        check(f'observe: {key}', rc == 0, err)
    check('observe: nothing is applied', brand()['transitions'] == {} and brand()['video_defaults']['energy']['policy'] == 'ask-each-run'
          and ws_tool('status', ws)[1]['config']['awaiting_confirmation'] == ['energy', 'motion.arrivals', 'sound.speaker', 'transitions.wipe'])
    rc, _, err = ws_tool('confirm', ws, 'energy', '--scope', 'ask')
    check('confirm: ask keeps it as the default', rc == 0 and brand()['video_defaults']['energy'] == {'value': None, 'policy': 'ask-each-run', 'default': 'high'}, err)
    rc, _, err = ws_tool('confirm', ws, 'transitions.wipe', '--scope', 'always')
    check('confirm: always applies it', rc == 0 and brand()['transitions']['wipe']['angle'] == 45, err)
    rc, _, err = ws_tool('confirm', ws, 'motion.arrivals', '--scope', 'video', '--video', '2026-01-31-demo')
    state = json.load(open(os.path.join(ws, 'videos', '2026-01-31-demo', 'state.json')))
    check('confirm: this video only goes to the video', rc == 0 and state['overrides'][0]['field'] == 'motion.arrivals' and 'learned' not in brand(), err)
    rc, _, err = ws_tool('confirm', ws, 'sound.speaker', '--scope', 'no')
    check('confirm: no drops it', rc == 0 and brand()['sound']['speaker'] is None and brand()['observed'] == {}, err)
    rc, _, err = ws_tool('confirm', ws, 'energy', '--scope', 'always')
    check('confirm: needs something pending', rc == 2 and 'pending' in err, err)
finish()
