#!/usr/bin/env python3
"""Tests for scripts/workspace.py (stdlib only). Run:  python3 -B tests/check_workspace.py"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), 'scripts', 'workspace.py')
FAILS = []


def run(*args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    p = subprocess.run([sys.executable, '-B', TOOL, *args], capture_output=True, text=True, env=env)
    out = json.loads(p.stdout) if p.stdout.strip() else None
    return p.returncode, out, p.stderr


def check(name, cond, detail=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{detail}]' if detail and not cond else ''))
    if not cond:
        FAILS.append(name)


def snapshot(root):
    out = {}
    for r, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(r, f)
            with open(p, 'rb') as fh:
                out[os.path.relpath(p, root)] = fh.read()
    return out


with tempfile.TemporaryDirectory() as tmp:
    ws = os.path.join(tmp, 'brand')

    rc, out, _ = run('status', ws)
    check('status: missing dir', rc == 0 and out['kind'] == 'missing')

    os.makedirs(ws)
    open(os.path.join(ws, '.DS_Store'), 'w').close()
    rc, out, _ = run('status', ws)
    check('status: empty dir (ignoring .DS_Store)', rc == 0 and out['kind'] == 'empty')

    brand = 'Test "Quoted" & Co'
    rc, out, err = run('init', ws, '--brand', brand)
    check('init: succeeds', rc == 0, err)
    for rel in ('config/workspace.json', 'config/brand.json', 'config/README.md', 'config/style-guide.md',
                'config/learnings.md', 'config/open-items.md', 'config/grounding/brand.md',
                'config/grounding/company.md', 'config/grounding/people.md'):
        check(f'init: wrote {rel}', os.path.isfile(os.path.join(ws, rel)))
    for rel in ('config/grounding/topics', 'config/assets/logos', 'config/assets/fonts', 'config/assets/audio',
                'config/assets/reference', 'config/characters', 'videos'):
        check(f'init: made {rel}/', os.path.isdir(os.path.join(ws, rel)))
    b = json.load(open(os.path.join(ws, 'config/brand.json')))
    check('init: brand name survives quoting', b['name'] == brand and b['schema'] == 1)
    readme = open(os.path.join(ws, 'config/README.md')).read()
    check('init: placeholders replaced', '{{' not in readme and brand in readme)

    rc, out, _ = run('status', ws)
    check('status: workspace', rc == 0 and out['kind'] == 'workspace' and out['brand'] == brand)
    check('status: fresh files are unfilled', 'style-guide.md' in out['config']['unfilled'] and not out['config']['missing'])
    check('status: brand.json gaps listed', 'url' in out['config']['brand_json_gaps'] and 'palette' in out['config']['brand_json_gaps'])
    check('status: ask-each-run defaults are not gaps', not any(g.startswith('video_defaults') for g in out['config']['brand_json_gaps']))

    before = snapshot(ws)
    rc, _, err = run('init', ws, '--brand', 'Other')
    check('init: refuses an existing workspace', rc == 2 and 'already a workspace' in err)
    check('init: refusal changed nothing', snapshot(ws) == before)

    junk = os.path.join(tmp, 'junk')
    os.makedirs(junk)
    open(os.path.join(junk, 'notes.txt'), 'w').write('x')
    rc, _, err = run('init', junk, '--brand', 'X')
    check('init: refuses a non-empty non-workspace', rc == 2 and 'not empty' in err)
    rc, out, _ = run('status', junk)
    check('status: unknown dir', out['kind'] == 'unknown')

    sg = os.path.join(ws, 'config/style-guide.md')
    text = open(sg).read().replace('<!-- schmimzab:unfilled -->\n', '')
    open(sg, 'w').write(text)
    rc, out, _ = run('status', ws)
    check('status: filled file moves to present', 'style-guide.md' in out['config']['present'])

    rc, out, err = run('new-video', ws, 'what-is-it', '--title', 'What is it?', '--date', '2026-01-31')
    check('new-video: succeeds', rc == 0 and out['video'] == 'videos/2026-01-31-what-is-it', err)
    vdir = os.path.join(ws, 'videos/2026-01-31-what-is-it')
    check('new-video: files and dirs', all(os.path.exists(os.path.join(vdir, x)) for x in
          ('state.json', 'brief.md', 'outline.md', 'storyboard', 'animatic', 'source', 'audio', 'renders', 'final', 'variants')))
    check('new-video: title in brief', 'What is it?' in open(os.path.join(vdir, 'brief.md')).read())
    rc, _, err = run('new-video', ws, 'what-is-it', '--date', '2026-02-01')
    check('new-video: refuses a duplicate slug', rc == 2 and 'already exists' in err)
    for bad in ('../escape', 'Has Caps', 'a--b', ''):
        rc, _, _ = run('new-video', ws, bad)
        check(f'new-video: refuses slug {bad!r}', rc == 2)
    check('new-video: nothing escaped the workspace', not os.path.exists(os.path.join(tmp, 'escape')))
    rc, _, _ = run('new-video', ws, 'ok', '--date', '31-01-2026')
    check('new-video: refuses a bad date', rc == 2)
    rc, _, _ = run('new-video', junk, 'ok')
    check('new-video: refuses a non-workspace', rc == 2)

    rc, out, _ = run('status', ws)
    v = out['videos'][0]
    check('status: video listed, next phase is 1', v['state'] == 'ok' and v['next_phase'] == '1-ground-truth' and 'outline.md' in v['unfilled'])
    rc, out, err = run('set-phase', ws, '2026-01-31-what-is-it', '1-ground-truth', 'approved')
    check('set-phase: succeeds', rc == 0, err)
    rc, out, _ = run('status', ws)
    check('status: next phase advances', out['videos'][0]['next_phase'] == '2-outline')
    rc, _, _ = run('set-phase', ws, '2026-01-31-what-is-it', '9-nope', 'approved')
    check('set-phase: refuses an unknown phase', rc == 2)
    rc, _, _ = run('set-phase', ws, '2026-01-31-what-is-it', '2-outline', 'done')
    check('set-phase: refuses an unknown status', rc == 2)
    rc, _, _ = run('set-phase', ws, '../../x', '2-outline', 'approved')
    check('set-phase: refuses a path as the video', rc == 2)

    # ---- sources
    check('init: made config/sources/', os.path.isdir(os.path.join(ws, 'config/sources')))
    art = os.path.join(tmp, 'art')
    os.makedirs(art)
    open(os.path.join(art, 'guide.pdf'), 'w').write('brand guide')
    open(os.path.join(art, 'old.mp4'), 'w').write('not really a video')
    open(os.path.join(art, 'logo.svg'), 'w').write('<svg/>')
    rc, out, err = run('add-source', ws, os.path.join(art, 'guide.pdf'))
    check('add-source: copies a document', rc == 0 and out['kind'] == 'document' and out['mode'] == 'copied'
          and os.path.isfile(os.path.join(ws, out['stored'])) and len(out['sha256']) == 64, err)
    rc, out, _ = run('add-source', ws, os.path.join(art, 'guide.pdf'))
    check('add-source: same file again is a duplicate', rc == 0 and out.get('duplicate') is True and out['id'] == 1)
    os.makedirs(os.path.join(art, 'v2'))
    open(os.path.join(art, 'v2', 'guide.pdf'), 'w').write('a different guide')
    rc, out, _ = run('add-source', ws, os.path.join(art, 'v2', 'guide.pdf'))
    check('add-source: same name, different content gets a new name', rc == 0 and out['stored'] == 'config/sources/guide-2.pdf')
    rc, out, _ = run('add-source', ws, os.path.join(art, 'old.mp4'), '--reference')
    check('add-source: --reference does not copy', rc == 0 and out['kind'] == 'video' and out['mode'] == 'reference' and out['stored'] is None)
    rc, out, _ = run('add-source', ws, os.path.join(art, 'logo.svg'), '--copy-limit-mb', '0.000001')
    check('add-source: over the size limit is referenced', rc == 0 and out['kind'] == 'image' and out['mode'] == 'reference' and 'referenced' in out['note'])
    rc, out, _ = run('add-source', ws, 'https://example.com/')
    check('add-source: URL logged as website', rc == 0 and out['kind'] == 'website' and out['mode'] == 'url')
    rc, out, _ = run('add-source', ws, 'https://example.com/')
    check('add-source: same URL is a duplicate', out.get('duplicate') is True)
    rc, out, _ = run('add-source', ws, art)
    check('add-source: a folder is referenced, never copied', rc == 0 and out['kind'] == 'folder' and out['mode'] == 'reference')
    rc, _, err = run('add-source', ws, os.path.join(art, 'nope.pdf'))
    check('add-source: refuses a missing file', rc == 2 and 'does not exist' in err)
    rc, _, _ = run('add-source', ws, os.path.join(ws, 'config/sources/guide.pdf'))
    check('add-source: refuses a file already in sources/', rc == 2)
    rc, _, _ = run('add-source', junk, 'https://example.com/')
    check('add-source: refuses a non-workspace', rc == 2)
    check('add-source: originals untouched', open(os.path.join(art, 'guide.pdf')).read() == 'brand guide')
    rc, out, _ = run('source-read', ws, '1', 'colours and voice taken')
    check('source-read: marks a source read', rc == 0 and out['read'] and out['note'] == 'colours and voice taken')
    rc, _, _ = run('source-read', ws, '99', 'x')
    check('source-read: refuses an unknown id', rc == 2)
    rc, out, _ = run('status', ws)
    srcs = out.get('sources', [])
    check('status: lists sources and read state', len(srcs) == 6 and srcs[0]['read'] is True and srcs[1]['read'] is False, str(srcs))

    prior = os.path.join(tmp, 'prior')
    for rel in ('brands/acme/README.md', 'brands/acme/tokens.json', 'brands/acme/logos/mark.jpg', 'docs/session-handoff.md',
                'docs/research-brief-topic.md', 'source/film/eng.py', 'source/film/fonts/Face-Bold.ttf',
                'examples/storyboards/board.png', 'examples/music/option-a.mp3', 'videos/final-v1.mp4'):
        p = os.path.join(prior, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'w').write('x')
    before = snapshot(prior)
    rc, out, _ = run('status', prior)
    check('status: prior-run dir', out['kind'] == 'prior-run' and out['inventory']['brands_found'] == ['acme'])
    rc, out, _ = run('inventory', prior)
    kinds = {b['kind']: b['count'] for b in out['buckets']}
    check('inventory: buckets', kinds == {'brand-books': 2, 'logos': 1, 'fonts': 1, 'lessons-docs': 1, 'research-docs': 1,
                                          'audio': 1, 'source-code': 1, 'videos': 1, 'example-images': 1}, str(kinds))
    check('inventory: read-only', snapshot(prior) == before)

    pyc = [r for r, d, _ in os.walk(os.path.dirname(HERE)) if '__pycache__' in d]
    check('no __pycache__ left in the plugin', not pyc, str(pyc))

print(f'\n{"PASS" if not FAILS else "FAIL: " + ", ".join(FAILS)}')
sys.exit(1 if FAILS else 0)
