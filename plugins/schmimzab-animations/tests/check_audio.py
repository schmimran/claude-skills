#!/usr/bin/env python3
"""Tests for brand audio: adding clips, laying a theme, placing clips and levels, on made-up tones.

    ~/.schmimzab/venv/bin/python -B tests/check_audio.py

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
SCRIPTS = os.path.join(os.path.dirname(HERE), 'scripts')
sys.path.insert(0, SCRIPTS)
FAILS = []


def check(name, cond, detail=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{detail}]' if detail and not cond else ''))
    if not cond:
        FAILS.append(name)


def finish():
    print(f'\n{"PASS" if not FAILS else "FAIL: " + ", ".join(FAILS)}')
    sys.exit(1 if FAILS else 0)


try:
    import numpy as np
    from engine import audio as AU
    from engine import sound as S
    from engine.timeline import Timeline
except ImportError as e:
    print(f'SKIP: {e}; brand audio is not tested')
    finish()
if not shutil.which('ffmpeg'):
    print('SKIP: ffmpeg is not installed; brand audio is not tested')
    finish()


def tone(path, parts):
    """A mono WAV of (seconds, amplitude) stretches of a 440 Hz tone, at 22050 Hz."""
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        for seconds, amp in parts:
            w.writeframes(b''.join(struct.pack('<h', int(32000 * amp * math.sin(2 * math.pi * 440 * i / 22050)))
                                   for i in range(int(seconds * 22050))))


def tool(*args):
    p = subprocess.run([sys.executable, '-B', os.path.join(SCRIPTS, 'workspace.py'), *args], capture_output=True, text=True)
    return p.returncode, (json.loads(p.stdout) if p.stdout.strip() else None), p.stderr


with tempfile.TemporaryDirectory() as tmp:
    ws = os.path.join(tmp, 'brand')
    tool('init', ws, '--brand', 'Example Works')
    theme, chime = os.path.join(tmp, 'theme.wav'), os.path.join(tmp, 'chime.wav')
    tone(theme, [(4, 0.5), (4, 0.05)])
    tone(chime, [(1.5, 0.1)])
    original = open(theme, 'rb').read()
    rc, out, err = tool('add-clip', ws, theme, '--id', 'theme-a', '--role', 'theme', '--rights', 'made for this test', '--from', '0', '--to', '8')
    check('add-clip: copies a cut into the brand', rc == 0 and abs(out['seconds'] - 8) < 0.05 and out['cut'] == [0.0, 8.0], err)
    rc, _, err = tool('add-clip', ws, chime, '--id', 'chime', '--role', 'chime', '--rights', 'made for this test')
    check('add-clip: adds a chime', rc == 0, err)
    check('add-clip: the source is untouched', open(theme, 'rb').read() == original)
    for name, args, word in (('never replaces a clip', ('--id', 'chime', '--role', 'chime', '--rights', 'x'), 'already'),
                             ('needs rights', ('--id', 'other', '--role', 'chime', '--rights', '  '), 'rights'),
                             ('refuses a style name', ('--id', 'calm', '--role', 'theme', '--rights', 'x'), 'lowercase'),
                             ('refuses a path as a name', ('--id', '../x', '--role', 'theme', '--rights', 'x'), 'lowercase'),
                             ('refuses an empty cut', ('--id', 'late', '--role', 'sting', '--rights', 'x', '--from', '60'), 'no audio')):
        rc, _, err = tool('add-clip', ws, chime, *args)
        check(f'add-clip: {name}', rc == 2 and word in err, err)
    check('add-clip: a refused cut leaves no file', not os.path.exists(os.path.join(ws, 'config', 'assets', 'audio', 'late.wav')))

    found = AU.clips(ws)
    line = Timeline(dict(version=1, energy='mid', scenes=[{'beat': 1, 'seconds': 4}, {'beat': 2, 'seconds': 4},
                                                         {'beat': 3, 'seconds': 4, 'pause': {'at': 1, 'seconds': 1, 'music': 'stop'}}]))
    bed, changes = AU.bed(line, AU.read(ws, found, 'theme-a'))
    level = lambda a, b: AU.loud_db(bed[int(a * S.SR):int(b * S.SR)])
    check('theme: loops to the film length', len(bed) == 12 * S.SR and level(8.2, 8.9) is not None)
    check('theme: a much quieter passage is a deliberate drop and stays', level(4.5, 7.5) < level(0.5, 3.5) - 15, f'{changes}')
    check('theme: stops during a pause', np.abs(bed[int(9.2 * S.SR):int(9.8 * S.SR)]).max() == 0)
    extra, placed = AU.place(line, ws, found, [dict(clip='chime', beat=2, at=0.5, gain_db=0.0)], bed, 3.0)
    over = AU.loud_db(extra[int(4.5 * S.SR):int(6 * S.SR)]) - AU.loud_db(bed)
    check('clips: placed at the beat time and levelled over the music',
          placed[0]['starts'] == 4.5 and abs(over - 3) < 0.6 and np.abs(extra[:int(4.4 * S.SR)]).max() == 0, f'{over} {placed}')
    louder = AU.place(line, ws, found, [dict(clip='chime', beat=2, at=0.5, gain_db=-6.0)], bed, 3.0)[1][0]['gain_db']
    check('clips: an adjustment moves the level', abs(louder - (placed[0]['gain_db'] - 6)) < 0.05)
    ones = np.ones((S.SR, 2))
    check('theme: a repeat never doubles the end', AU.loop(ones, 92600).max() <= 1.0001)
    pitches, alike = S.voice_pitches({'a': 60, 'b': None, 'c': None, 'd': None})
    notes = sorted(pitches.values())
    check('voices: unset voices are kept apart', min(y - x for x, y in zip(notes, notes[1:])) >= 4 and not alike, str(pitches))
    check('voices: two set voices that are too close are reported', S.voice_pitches({'a': 60, 'b': 61})[1] != [])
    with open(os.path.join(ws, 'config', 'assets', 'audio', 'chime.wav'), 'ab') as fh:
        fh.write(b'\0\0')
    try:
        AU.read(ws, found, 'chime')
        check('clips: a changed file is refused', False)
    except S.SoundError as e:
        check('clips: a changed file is refused', 'changed' in str(e), str(e))
finish()
