#!/usr/bin/env python3
"""Light tests for produce.py, on a made-up brand in a temporary workspace.

    ~/.schmimzab/venv/bin/python -B tests/check_produce.py

Skips (exit 0) without the drawing packages, ffmpeg or ffprobe.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), 'scripts')
FAILS = []

try:
    import numpy  # noqa: F401
    import scipy  # noqa: F401
    import skia   # noqa: F401
except ImportError as e:
    print(f'SKIP: {e}; produce.py is not tested')
    sys.exit(0)
if not (shutil.which('ffmpeg') and shutil.which('ffprobe')):
    print('SKIP: ffmpeg or ffprobe is missing; produce.py is not tested')
    sys.exit(0)


def check(name, cond, detail=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{detail}]' if detail and not cond else ''))
    if not cond:
        FAILS.append(name)


def run(tool, *args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    p = subprocess.run([sys.executable, '-B', os.path.join(SCRIPTS, tool), *args], capture_output=True, text=True, env=env)
    return p.returncode, (json.loads(p.stdout) if p.stdout.strip() else None), p.stderr


SCENES = '''
def one(s):
    s.room()
    s.character('host', s.L.cx, s.L.ground)
    s.caption('A short first caption.')

def two(s):
    s.ground('card_ground')
    s.caption('One two three four five six seven eight nine ten eleven twelve thirteen.')

BEATS = [dict(n=1, draw=one), dict(n=2, draw=two)]
'''

with tempfile.TemporaryDirectory() as tmp:
    ws = os.path.join(tmp, 'brand')
    run('workspace.py', 'init', ws, '--brand', 'Example Works')
    run('workspace.py', 'new-video', ws, 'demo', '--date', '2026-01-31')
    video = '2026-01-31-demo'
    vdir = os.path.join(ws, 'videos', video)
    cdir = os.path.join(ws, 'config', 'characters', 'host')
    os.makedirs(cdir)
    json.dump({'name': 'Host', 'hair': {'style': 'bun'}}, open(os.path.join(cdir, 'character.json'), 'w'))
    source = os.path.join(vdir, 'source')
    os.makedirs(source, exist_ok=True)
    open(os.path.join(source, 'scenes.py'), 'w').write(SCENES)
    tpath = os.path.join(source, 'timeline.json')
    json.dump({'version': 1, 'fps': 30, 'scenes': [
        {'beat': 1, 'seconds': 4, 'speech': [{'who': 'host', 'at': 1, 'seconds': 1}]},
        {'beat': 2, 'seconds': 3.5, 'transition': {'type': 'wipe', 'seconds': 0.5}}]}, open(tpath, 'w'))

    # ---- stills, options, early music
    rc, out, err = run('produce.py', 'stills', ws, video, '--formats', 'square')
    check('stills: sheet and one still per beat', rc == 0 and len(os.listdir(os.path.join(ws, out['folder']))) == 6, err)
    opts = os.path.join(tmp, 'options.json')
    json.dump([{'label': 'A', 'settings': {'glasses': True}}, {'label': 'B', 'settings': {'hair': {'style': 'curly'}}}], open(opts, 'w'))
    rc, out, err = run('produce.py', 'options', ws, 'host', '--file', opts)
    saved = json.load(open(os.path.join(ws, out['settings']))) if rc == 0 else []
    check('options: sheet, and partial settings keep the rest', rc == 0 and os.path.getsize(os.path.join(ws, out['sheet'])) > 0
          and saved[1]['character']['name'] == 'Host' and saved[1]['character']['hair']['style'] == 'curly', err)
    check('options: the character is unchanged', json.load(open(os.path.join(cdir, 'character.json')))['hair'] == {'style': 'bun'})
    json.dump([{'label': 'A', 'settings': {'wings': 1}}, {'label': 'B', 'settings': {}}], open(opts, 'w'))
    rc, _, err = run('produce.py', 'options', ws, 'host', '--file', opts)
    check('options: refuses an unknown setting', rc == 2 and 'wings' in err, err)
    rc, out, err = run('animate.py', 'music', ws, video)
    check('music: options before any draft', rc == 0 and out['folder'].endswith(os.path.join('audio', 'music-options-v1')), err)
    rc, out, err = run('animate.py', 'check', ws, video, '--formats', 'square')
    check('check: a caption that reads too fast is reported', rc == 0 and any('words a second' in i['issue'] and i['beat'] == 2 for i in out['issues']), err)

    # ---- draft, review
    run('animate.py', 'render', ws, video, '--formats', 'square', '--jobs', '1')
    run('animate.py', 'sound', ws, video, '--draft', '1', '--music', 'calm')
    rc, out, err = run('produce.py', 'review', ws, video, '--draft', '1', '--sound', '1')
    text = open(os.path.join(ws, out['review'])).read() if rc == 0 else ''
    check('review: sheet, checks and honesty', rc == 0 and 'words a second' in text and 'LUFS' in text
          and 'watched' in text and os.path.isfile(os.path.join(ws, out['sheets'][0])), err)

    # ---- release refuses, then accepts
    rc, _, err = run('produce.py', 'release', ws, video, '--draft', '1', '--sound', '1')
    check('release: refuses open issues', rc == 2 and 'words a second' in err and not os.listdir(os.path.join(vdir, 'final')), err)
    rc, _, err = run('produce.py', 'release', ws, video, '--draft', '1')
    check('release: sound or silent must be said', rc == 2 and '--silent' in err, err)

    # ---- retime
    before = open(tpath).read()
    rc, _, err = run('produce.py', 'retime', ws, video, '--beat', '1=-3')
    check('retime: refuses what no longer fits, writing nothing', rc == 2 and open(tpath).read() == before
          and not os.path.exists(os.path.join(source, 'history')), err)
    rc, out, err = run('produce.py', 'retime', ws, video, '--scale', '1.5', '--beat', '2=1')
    data = json.load(open(tpath))
    check('retime: scales lengths and speech, then adds', rc == 0
          and data['scenes'][0]['seconds'] == 6 and data['scenes'][0]['speech'][0]['at'] == 1.5
          and data['scenes'][1]['seconds'] == 6.25, err + str(data))
    check('retime: keeps the old timeline', rc == 0 and open(os.path.join(ws, out['kept'])).read() == before)
    rc, _, err = run('produce.py', 'release', ws, video, '--draft', '1', '--sound', '1')
    check('release: says the source has moved on', rc == 2 and 'has changed since draft 1' in err, err)

    run('animate.py', 'render', ws, video, '--formats', 'square', '--jobs', '1')
    rc, out, err = run('produce.py', 'review', ws, video, '--draft', '2')
    check('review: lists what changed', rc == 0 and out['compared_with'] == 1 and any('length' in c for c in out['changes']), err)
    run('animate.py', 'sound', ws, video, '--draft', '2', '--music', 'calm')
    rc, rel, err = run('produce.py', 'release', ws, video, '--draft', '2', '--sound', '1', '--accept-issues')
    check('release: accepted issues are recorded', rc == 0 and (rel['accepted_issues'] == [] or json.load(
        open(os.path.join(ws, rel['folder'], 'manifest.json')))['accepted_issues']), err)

    # ---- variant
    rc, out, err = run('produce.py', 'variant', ws, video, '--release', '1', '--height', '360')
    if rc == 0:
        p = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,width,height', '-of', 'json',
                            os.path.join(ws, out['files'][0])], capture_output=True, text=True)
        streams = json.loads(p.stdout)['streams']
    check('variant: smaller, with sound', rc == 0 and any(s.get('width') == 360 and s.get('height') == 360 for s in streams)
          and any(s['codec_type'] == 'audio' for s in streams), err)
    rc, _, err = run('produce.py', 'variant', ws, video, '--release', '1', '--height', '2160')
    check('variant: no upscaling', rc == 2, err)
    rc, _, err = run('produce.py', 'variant', ws, video, '--release', '9', '--height', '360')
    check('variant: refuses a missing release', rc == 2, err)
    open(os.path.join(ws, rel['files'][0]), 'ab').write(b'x')
    rc, _, err = run('produce.py', 'variant', ws, video, '--release', '1', '--height', '480')
    check('variant: refuses an altered release', rc == 2 and 'manifest' in err
          and not [n for n in os.listdir(os.path.join(vdir, 'variants')) if n.endswith('.partial')], err)

    # ---- characters
    spec = os.path.join(tmp, 'spec.json')
    json.dump({'head': 'round', 'glasses': 'round'}, open(spec, 'w'))
    rc, out, err = run('produce.py', 'options', ws, 'newcomer', '--file',
                       (lambda p: (json.dump([{'label': 'A', 'settings': {'head': 'long'}}, {'label': 'B', 'settings': {}}], open(p, 'w')), p)[1])(os.path.join(tmp, 'o.json')))
    check('character: options for one that does not exist yet', rc == 0, err)
    rc, _, err = run('workspace.py', 'save-character', ws, 'newcomer', '--file', spec, '--real-person')
    check('character: a real person needs consent', rc == 2 and 'consent' in err
          and not os.path.exists(os.path.join(ws, 'config', 'characters', 'newcomer', 'character.json')), err)
    rc, out, err = run('workspace.py', 'save-character', ws, 'newcomer', '--file', spec, '--real-person', '--consent', 'test subject agreed', '--note', 'first')
    check('character: saved with consent', rc == 0 and out['real_person'] and out['earlier_version'] is None, err)
    rc, out, err = run('workspace.py', 'save-character', ws, 'newcomer', '--file', spec)
    check('character: saving again keeps the earlier version', rc == 0 and out['earlier_version'].endswith(os.path.join('versions', 'v1')), err)
    rc, out, err = run('produce.py', 'sheet', ws, 'newcomer')
    check('character: approval sheet', rc == 0 and os.path.isfile(os.path.join(ws, out['sheet'])), err)
    rc, out, err = run('animate.py', 'voice', ws, 'newcomer')
    check('character: voice sample', rc == 0 and os.path.isfile(os.path.join(ws, out['file'])) and 'excited' in out['moods'], err)

    bundle, other = os.path.join(tmp, 'bundle'), os.path.join(tmp, 'other-brand')
    rc, _, err = run('workspace.py', 'export-character', ws, 'newcomer', bundle)
    check('bundle: exported with consent and sheet', rc == 0 and sorted(os.listdir(bundle)) ==
          ['character-bundle.json', 'character.json', 'consent.json', 'notes.md', 'sheet.png'], f'{err}')
    run('workspace.py', 'init', other, '--brand', 'Other')
    rc, out, err = run('workspace.py', 'import-character', other, bundle)
    check('bundle: imported into another workspace', rc == 0 and out['real_person']
          and run('produce.py', 'sheet', other, 'newcomer')[0] == 0, err)
    rc, _, err = run('workspace.py', 'import-character', other, bundle)
    check('bundle: never replaces a character', rc == 2 and 'already' in err, err)
    third = os.path.join(tmp, 'third-brand')
    run('workspace.py', 'init', third, '--brand', 'Third')
    os.rename(os.path.join(bundle, 'consent.json'), os.path.join(tmp, 'elsewhere.json'))
    os.symlink(os.path.join(tmp, 'elsewhere.json'), os.path.join(bundle, 'consent.json'))
    rc, _, err = run('workspace.py', 'import-character', third, bundle)
    check('bundle: a linked file is refused and nothing is written', rc == 2 and 'link' in err
          and not os.path.exists(os.path.join(third, 'config', 'characters', 'newcomer')), err)

    # ---- variants recorded at intake
    rc, out, err = run('workspace.py', 'set-outputs', ws, video, '--main', 'square', '--variant', 'height=360', '--variant', 'silent')
    check('outputs: main and variants are recorded',
          rc == 0 and [v['id'] for v in out['variants']] == ['square-360p', 'square-silent'], err)
    rc, _, err = run('workspace.py', 'set-outputs', ws, video, '--main', 'square', '--variant', 'format=square')
    check('outputs: a variant equal to the main is refused', rc == 2 and 'same as the main' in err, err)
    rc, out, err = run('produce.py', 'release', ws, video, '--draft', '2', '--sound', '1', '--accept-issues')
    made = {f['variant']: f['file'] for f in json.load(open(os.path.join(ws, out['folder'], 'manifest.json')))['files']} if rc == 0 else {}
    check('release: makes the recorded variants', set(made) == {None, 'square-360p', 'square-silent'}, f'{made} {err}')
    number = out['folder'].rsplit('-v', 1)[-1] if rc == 0 else '0'
    rc, extra, err = run('produce.py', 'variant', ws, video, '--release', number, '--height', '480')
    check('variant: never enlarges a small copy in a release',
          rc == 0 and extra['files'] and not any('360p' in f for f in extra['files']), f'{extra} {err}')
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'scripts'))
    import animate as ANIM
    run('workspace.py', 'set-outputs', ws, video, '--main', 'square:night')
    check('outputs: naming a shape keeps the main look', ANIM.wanted_outputs(ws, video, ['square'], None) == (['square'], 'night'))
    sp = os.path.join(vdir, 'state.json')
    state = json.load(open(sp))
    state['variants'] = [dict(id='x', format='square', look=None, silent=False,
                              height="360':-2,metadata=mode=print:file=planted.txt,scale='2")]
    json.dump(state, open(sp, 'w'))
    before = sorted(os.listdir(os.path.join(vdir, 'final')))
    rc, _, err = run('produce.py', 'release', ws, video, '--draft', '2', '--sound', '1', '--accept-issues')
    check('release: a crafted variant in state.json is refused before anything is made', rc == 2
          and 'would not write' in err and sorted(os.listdir(os.path.join(vdir, 'final'))) == before, err)
    run('workspace.py', 'set-outputs', ws, video, '--main', 'square', '--variant', 'format=portrait')
    rc, _, err = run('produce.py', 'release', ws, video, '--draft', '2', '--sound', '1')
    check('release: a variant with no render is reported', rc == 2 and 'not covered' in err, err)

    pyc = [r for r, _, _ in os.walk(os.path.dirname(HERE)) if '__pycache__' in r]
    check('no __pycache__ left behind', not pyc, str(pyc))

print(f'\n{"PASS" if not FAILS else "FAIL: " + ", ".join(FAILS)}')
sys.exit(1 if FAILS else 0)
