"""The one spoken line a video may end on: the owner's recording, or until there is one, a placeholder
from the Mac's built-in voices.

Apple's licence limits those voices to personal, non-commercial use, so a mix that holds one is marked
and cannot be released.
"""
import os
import re
import shutil
import subprocess
import tempfile
import wave

from . import sound as S

VOICE_RE = re.compile(r'^\w[\w ()_.,-]{0,60}$')        # letters of any language; never starts with '-'


def placeholder(ffmpeg, text, voice=None):
    """`text` spoken by `say`, as float stereo at the mix's rate."""
    say = shutil.which('say')
    if not say:
        raise S.SoundError('there is no Mac `say` command here; add a recording as a "line" clip and name it as the take')
    if voice is not None and not VOICE_RE.match(voice):
        raise S.SoundError(f'not a voice name: {voice!r}')
    with tempfile.TemporaryDirectory() as tmp:
        words, spoken, out = (os.path.join(tmp, n) for n in ('line.txt', 'line.aiff', 'line.wav'))
        with open(words, 'w', encoding='utf-8') as fh:
            fh.write(text)                                      # a file, so no text is ever read as an option
        steps = ([say, *(['-v', voice] if voice else []), '-o', spoken, '-f', words],
                 [ffmpeg, '-nostdin', '-n', '-loglevel', 'error', '-i', spoken, '-ac', '2', '-ar', str(S.SR),
                  '-c:a', 'pcm_s16le', out])
        for cmd in steps:
            try:
                p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            except subprocess.TimeoutExpired:
                raise S.SoundError('the placeholder voice took over two minutes and was stopped')
            if p.returncode:
                raise S.SoundError(f'the placeholder voice could not be made: {p.stderr[-300:]}')
        with wave.open(out) as w:
            data = S.pcm(w)
    if not len(data):
        raise S.SoundError('the placeholder voice came out empty')
    return data
