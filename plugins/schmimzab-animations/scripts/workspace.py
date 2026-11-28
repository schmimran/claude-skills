#!/usr/bin/env python3
"""Brand workspace tool for schmimzab-animations (stdlib only).

    workspace.py status <dir>                              what is at <dir>, as JSON
    workspace.py init <dir> --brand "<name>"               scaffold a brand workspace
    workspace.py new-video <dir> <slug> [--title T] [--date YYYY-MM-DD]
    workspace.py set-phase <dir> <video-dir-name> <phase> <status>
    workspace.py add-source <dir> <path-or-url> [--reference]   log (and copy) an artifact the owner supplied
    workspace.py source-read <dir> <id> "<note>"            mark a logged source as read
    workspace.py inventory <dir>                           list prior-run material and where it would go

Nothing here overwrites an existing file. `inventory` and `status` never write.
The layout and field meanings are documented in references/workspace-spec.md.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import sys

SCHEMA = 1
HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(os.path.dirname(HERE), 'references', 'templates')
UNFILLED = '<!-- schmimzab:unfilled -->'
IGNORED = {'.DS_Store', 'Thumbs.db'}

CONFIG_DIRS = ['grounding', 'grounding/topics', 'assets/logos', 'assets/fonts', 'assets/audio',
               'assets/reference', 'characters', 'sources']
# (path under config/, template file)
CONFIG_FILES = [
    ('README.md', 'config-readme.md'),
    ('style-guide.md', 'style-guide.md'),
    ('learnings.md', 'learnings.md'),
    ('open-items.md', 'open-items.md'),
    ('grounding/brand.md', 'grounding-brand.md'),
    ('grounding/company.md', 'grounding-company.md'),
    ('grounding/people.md', 'grounding-people.md'),
]
VIDEO_DIRS = ['storyboard', 'animatic', 'source', 'audio', 'renders', 'final', 'variants']
PHASES = ['1-ground-truth', '2-outline', '3-sketch-storyboard', '4-animation-storyboard',
          '5-first-draft', '6-polish', '7-variants']
STATUSES = ['pending', 'in-progress', 'awaiting-approval', 'approved', 'skipped']
SLUG_RE = re.compile(r'^[a-z0-9]+(-[a-z0-9]+)*$')
VIDEO_DIR_RE = re.compile(r'^(\d{4}-\d{2}-\d{2})-([a-z0-9]+(?:-[a-z0-9]+)*)$')


class Refuse(Exception):
    """A request the tool will not carry out. Exit code 2."""


def today():
    return datetime.date.today().isoformat()


def entries(path):
    return sorted(e for e in os.listdir(path) if e not in IGNORED)


def read_json(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def write_new(path, text):
    """Create a file; refuse if it already exists."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(path, 'x', encoding='utf-8') as fh:
            fh.write(text)
    except FileExistsError:
        raise Refuse(f'refusing to overwrite {path}')


def write_json(path, data, new=True):
    text = json.dumps(data, indent=2, ensure_ascii=False) + '\n'
    if new:
        write_new(path, text)
    else:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            fh.write(text)
        os.replace(tmp, path)


def template(name, **subs):
    with open(os.path.join(TEMPLATES, name), encoding='utf-8') as fh:
        text = fh.read()
    for k, v in subs.items():
        text = text.replace('{{' + k + '}}', v)
    return text


def is_unfilled(path):
    try:
        with open(path, encoding='utf-8') as fh:
            return UNFILLED in fh.read(4096)
    except (OSError, UnicodeDecodeError):
        return False


# ---------------------------------------------------------------- inventory

BUCKETS = [
    # key, proposed destination, what to do
    ('brand-books', 'config/style-guide.md + config/brand.json', 'merge by hand, keeping where each value came from'),
    ('logos', 'config/assets/logos/', 'copy; note whether each is an original or a screenshot'),
    ('fonts', 'config/assets/fonts/', 'copy one of each file name'),
    ('reference-images', 'config/assets/reference/', 'copy what a character or look is based on'),
    ('lessons-docs', 'config/learnings.md', 'distil what applies to this brand; do not paste whole'),
    ('research-docs', 'config/grounding/topics/', 'copy as a topic file, keeping sources'),
    ('audio', 'config/assets/audio/', 'copy chosen music and lead-ins; note which was chosen'),
    ('source-code', 'videos/<date>-<slug>/source/ or config/characters/<name>/', 'decide per file; engine copies are not needed'),
    ('videos', 'videos/<date>-<slug>/final/', 'copy finals only'),
    ('example-images', '(reference only)', 'storyboards, option sheets and key frames; copy only if still useful'),
    ('other', '(unclassified)', 'look before deciding'),
]
IMG = {'.png', '.jpg', '.jpeg', '.svg', '.webp', '.gif'}
SOURCE_KINDS = [
    ('video', {'.mp4', '.mov', '.webm', '.m4v', '.avi', '.mkv'}),
    ('audio', {'.mp3', '.wav', '.m4a', '.aiff', '.flac', '.ogg'}),
    ('image', IMG | {'.heic', '.tif', '.tiff', '.bmp'}),
    ('document', {'.pdf', '.md', '.txt', '.rtf', '.doc', '.docx', '.ppt', '.pptx', '.key', '.pages', '.html', '.htm', '.json', '.csv'}),
    ('font', {'.ttf', '.otf', '.woff', '.woff2'}),
]
COPY_LIMIT_MB = 200.0


def classify(rel):
    low = rel.lower().replace(os.sep, '/')
    base = low.rsplit('/', 1)[-1]
    ext = os.path.splitext(base)[1]
    parts = low.split('/')
    if ext in ('.ttf', '.otf', '.woff', '.woff2'):
        return 'fonts'
    if ext in ('.mp4', '.mov', '.webm'):
        return 'videos'
    if ext in ('.mp3', '.wav', '.m4a', '.aiff', '.flac'):
        return 'audio'
    if ext in ('.py', '.sh'):
        return 'source-code'
    if ext in IMG:
        if any('logo' in p for p in parts):
            return 'logos'
        if any(p in ('brands', 'brand', 'reference') for p in parts[:-1]):
            return 'reference-images'
        return 'example-images'
    if base == 'tokens.json' or (ext == '.md' and any(p in ('brands', 'brand') for p in parts[:-1])):
        return 'brand-books'
    if ext == '.md':
        if 'research' in base or 'brief' in base:
            return 'research-docs'
        if any(w in base for w in ('handoff', 'playbook', 'lesson', 'learning')):
            return 'lessons-docs'
    return 'other'


def inventory(path):
    found = {k: [] for k, _, _ in BUCKETS}
    total = 0
    for root, dirs, files in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED and not os.path.islink(os.path.join(root, d)))
        for f in sorted(files):
            if f in IGNORED:
                continue
            rel = os.path.relpath(os.path.join(root, f), path)
            found[classify(rel)].append(rel)
            total += 1
    brands = []
    for cand in ('brands', 'brand'):
        for root, dirs, _ in os.walk(path):
            if os.path.basename(root) == cand:
                brands += [d for d in sorted(dirs) if d not in IGNORED]
    buckets = []
    for key, dest, action in BUCKETS:
        if found[key]:
            buckets.append(dict(kind=key, count=len(found[key]), proposed_destination=dest, action=action,
                                sample=found[key][:8]))
    return dict(path=os.path.abspath(path), files=total, brands_found=sorted(set(brands)), buckets=buckets,
                note='Inventory only. Nothing was copied. Copy a bucket only after the owner agrees.')


def looks_like_prior_run(path):
    inv = inventory(path)
    kinds = {b['kind'] for b in inv['buckets']}
    return bool(kinds & {'brand-books', 'lessons-docs', 'source-code', 'videos'}), inv


# ---------------------------------------------------------------- status

def video_status(vdir):
    name = os.path.basename(vdir)
    out = dict(dir=name, state='missing-state')
    sp = os.path.join(vdir, 'state.json')
    if not os.path.isfile(sp):
        return out
    try:
        st = read_json(sp)
    except (ValueError, OSError) as e:
        out.update(state='unreadable-state', error=str(e))
        return out
    phases = {p: (st.get('phases', {}).get(p) or {}).get('status', 'pending') for p in PHASES}
    nxt = next((p for p in PHASES if phases[p] not in ('approved', 'skipped')), None)
    unfilled = [f for f in ('brief.md', 'outline.md') if is_unfilled(os.path.join(vdir, f))]
    out.update(state='ok', slug=st.get('slug'), title=st.get('title'), updated=st.get('updated'), phases=phases,
               next_phase=nxt, unfilled=unfilled, overrides=st.get('overrides', []))
    return out


def status(path):
    path = os.path.abspath(path)
    out = dict(path=path, kind='missing', schema=None, brand=None)
    if not os.path.exists(path):
        return out
    if not os.path.isdir(path):
        out['kind'] = 'not-a-directory'
        return out
    marker = os.path.join(path, 'config', 'workspace.json')
    if not os.path.isfile(marker):
        if not entries(path):
            out['kind'] = 'empty'
            return out
        prior, inv = looks_like_prior_run(path)
        out['kind'] = 'prior-run' if prior else 'unknown'
        out['inventory'] = inv
        return out
    out['kind'] = 'workspace'
    try:
        ws = read_json(marker)
    except (ValueError, OSError) as e:
        out.update(kind='broken-workspace', error=f'config/workspace.json: {e}')
        return out
    out.update(schema=ws.get('schema'), brand=ws.get('brand'), created=ws.get('created'))
    if ws.get('schema') != SCHEMA:
        out['schema_note'] = f'workspace is schema {ws.get("schema")}; this tool writes schema {SCHEMA}'
    cfg = os.path.join(path, 'config')
    present, missing, unfilled = [], [], []
    for rel, _ in CONFIG_FILES + [('brand.json', None)]:
        p = os.path.join(cfg, rel)
        if not os.path.isfile(p):
            missing.append(rel)
        elif is_unfilled(p):
            unfilled.append(rel)
        else:
            present.append(rel)
    brand_gaps = []
    bp = os.path.join(cfg, 'brand.json')
    if os.path.isfile(bp):
        try:
            b = read_json(bp)
            for key in ('url', 'palette', 'fonts', 'lines'):
                v = b.get(key)
                if not v or (isinstance(v, dict) and not any(v.values())):
                    brand_gaps.append(key)
            for key, d in (b.get('video_defaults') or {}).items():
                if isinstance(d, dict) and d.get('value') is None and d.get('policy') != 'ask-each-run':
                    brand_gaps.append(f'video_defaults.{key}')
        except (ValueError, OSError) as e:
            brand_gaps.append(f'brand.json unreadable: {e}')
    assets = {}
    for d in ('assets/logos', 'assets/fonts', 'assets/audio', 'assets/reference', 'characters', 'grounding/topics'):
        p = os.path.join(cfg, d)
        assets[d] = len(entries(p)) if os.path.isdir(p) else 0
    out['config'] = dict(present=present, missing=missing, unfilled=unfilled, brand_json_gaps=brand_gaps, counts=assets)
    try:
        out['sources'] = [dict(id=e.get('id'), kind=e.get('kind'), mode=e.get('mode'), origin=e.get('origin'),
                               stored=e.get('stored'), read=bool(e.get('read')))
                          for e in load_sources(path)['sources']]
    except (ValueError, OSError, KeyError, AttributeError) as e:
        out['sources_error'] = f'config/sources/sources.json: {e}'
    vroot = os.path.join(path, 'videos')
    vids = []
    if os.path.isdir(vroot):
        for name in entries(vroot):
            if os.path.isdir(os.path.join(vroot, name)):
                vids.append(video_status(os.path.join(vroot, name)))
    out['videos'] = vids
    return out


# ---------------------------------------------------------------- init / new-video / set-phase

def init(path, brand):
    brand = brand.strip()
    if not brand:
        raise Refuse('a brand name is required')
    path = os.path.abspath(path)
    if os.path.exists(path):
        if not os.path.isdir(path):
            raise Refuse(f'{path} is not a directory')
        if os.path.isfile(os.path.join(path, 'config', 'workspace.json')):
            raise Refuse(f'{path} is already a workspace; init never re-scaffolds')
        if entries(path):
            raise Refuse(f'{path} is not empty and is not a workspace; refusing to scaffold into it')
    cfg = os.path.join(path, 'config')
    created = []
    for d in CONFIG_DIRS:
        os.makedirs(os.path.join(cfg, d), exist_ok=True)
    os.makedirs(os.path.join(path, 'videos'), exist_ok=True)
    day = today()
    for rel, tpl in CONFIG_FILES:
        write_new(os.path.join(cfg, rel), template(tpl, BRAND_NAME=brand, DATE=day))
        created.append('config/' + rel)
    b = json.loads(template('brand.json'))
    b['schema'], b['name'] = SCHEMA, brand
    write_json(os.path.join(cfg, 'brand.json'), b)
    created.append('config/brand.json')
    write_json(os.path.join(cfg, 'workspace.json'), dict(schema=SCHEMA, brand=brand, created=day, tool='schmimzab-animations'))
    created.append('config/workspace.json')
    return dict(path=path, brand=brand, created=created, dirs=['config/' + d for d in CONFIG_DIRS] + ['videos'])


def require_workspace(path):
    path = os.path.abspath(path)
    if not os.path.isfile(os.path.join(path, 'config', 'workspace.json')):
        raise Refuse(f'{path} is not a workspace (no config/workspace.json)')
    return path


def new_video(path, slug, title=None, date=None):
    path = require_workspace(path)
    if not SLUG_RE.match(slug):
        raise Refuse('slug must be lowercase letters, digits and single hyphens, e.g. what-is-it')
    date = date or today()
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        raise Refuse('date must be YYYY-MM-DD')
    vroot = os.path.join(path, 'videos')
    os.makedirs(vroot, exist_ok=True)
    for name in entries(vroot):
        m = VIDEO_DIR_RE.match(name)
        if m and m.group(2) == slug:
            raise Refuse(f'a video with slug "{slug}" already exists: videos/{name}')
    name = f'{date}-{slug}'
    vdir = os.path.join(vroot, name)
    os.makedirs(vdir)
    for d in VIDEO_DIRS:
        os.makedirs(os.path.join(vdir, d))
    title = (title or slug.replace('-', ' ')).strip()
    brand = read_json(os.path.join(path, 'config', 'workspace.json')).get('brand', '')
    subs = dict(BRAND_NAME=brand, DATE=date, TITLE=title, SLUG=slug)
    write_new(os.path.join(vdir, 'brief.md'), template('brief.md', **subs))
    write_new(os.path.join(vdir, 'outline.md'), template('outline.md', **subs))
    write_json(os.path.join(vdir, 'state.json'), dict(
        schema=SCHEMA, slug=slug, title=title, created=date, updated=date,
        phases={p: dict(status='pending') for p in PHASES}, overrides=[]))
    return dict(video=f'videos/{name}', created=['state.json', 'brief.md', 'outline.md'], dirs=VIDEO_DIRS)


def set_phase(path, video, phase, st):
    path = require_workspace(path)
    if not VIDEO_DIR_RE.match(video):
        raise Refuse('video must be a folder name under videos/, e.g. 2026-01-31-what-is-it')
    if phase not in PHASES:
        raise Refuse(f'phase must be one of: {", ".join(PHASES)}')
    if st not in STATUSES:
        raise Refuse(f'status must be one of: {", ".join(STATUSES)}')
    sp = os.path.join(path, 'videos', video, 'state.json')
    if not os.path.isfile(sp):
        raise Refuse(f'no state.json at videos/{video}')
    data = read_json(sp)
    data.setdefault('phases', {}).setdefault(phase, {})
    data['phases'][phase].update(status=st, updated=today())
    data['updated'] = today()
    write_json(sp, data, new=False)
    return dict(video=f'videos/{video}', phase=phase, status=st)


# ---------------------------------------------------------------- sources

def sources_path(ws):
    return os.path.join(ws, 'config', 'sources', 'sources.json')


def load_sources(ws):
    p = sources_path(ws)
    if not os.path.isfile(p):
        return dict(schema=SCHEMA, sources=[])
    return read_json(p)


def save_sources(ws, log):
    os.makedirs(os.path.dirname(sources_path(ws)), exist_ok=True)
    write_json(sources_path(ws), log, new=False)


def source_kind(name):
    ext = os.path.splitext(name.lower())[1]
    for kind, exts in SOURCE_KINDS:
        if ext in exts:
            return kind
    return 'other'


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def add_source(path, src, reference=False, copy_limit_mb=COPY_LIMIT_MB):
    ws = require_workspace(path)
    log = load_sources(ws)
    items = log.setdefault('sources', [])
    nid = max([e.get('id', 0) for e in items] or [0]) + 1
    src = src.strip()
    if re.match(r'^https?://', src, re.I):
        for e in items:
            if e.get('origin') == src:
                return dict(e, duplicate=True)
        entry = dict(id=nid, kind='website', mode='url', origin=src, stored=None, size=None, sha256=None, added=today(), read=None, note='')
    else:
        real = os.path.realpath(os.path.expanduser(src))
        if not os.path.exists(real):
            raise Refuse(f'{src} does not exist')
        sdir = os.path.realpath(os.path.join(ws, 'config', 'sources'))
        if real == sdir or real.startswith(sdir + os.sep):
            raise Refuse(f'{src} is already inside config/sources/')
        if os.path.isdir(real):
            for e in items:
                if e.get('origin') == real:
                    return dict(e, duplicate=True)
            entry = dict(id=nid, kind='folder', mode='reference', origin=real, stored=None, size=None, sha256=None, added=today(), read=None,
                         note='a folder is never copied; run inventory on it')
        else:
            digest, size = sha256_of(real), os.path.getsize(real)
            for e in items:
                if e.get('sha256') == digest:
                    return dict(e, duplicate=True)
            entry = dict(id=nid, kind=source_kind(real), mode='reference', origin=real, stored=None, size=size, sha256=digest, added=today(), read=None, note='')
            too_big = size > copy_limit_mb * 1024 * 1024
            if too_big:
                entry['note'] = f'over {copy_limit_mb:g} MB; referenced, not copied'
            if not reference and not too_big:
                os.makedirs(sdir, exist_ok=True)
                stem, ext = os.path.splitext(os.path.basename(real))
                name, n = stem + ext, 1
                while os.path.exists(os.path.join(sdir, name)) or name == 'sources.json':
                    n += 1
                    name = f'{stem}-{n}{ext}'
                shutil.copy2(real, os.path.join(sdir, name))
                entry.update(mode='copied', stored='config/sources/' + name)
    items.append(entry)
    save_sources(ws, log)
    return entry


def source_read(path, sid, note):
    ws = require_workspace(path)
    log = load_sources(ws)
    for e in log.get('sources', []):
        if str(e.get('id')) == str(sid):
            e.update(read=today(), note=note.strip())
            save_sources(ws, log)
            return e
    raise Refuse(f'no source with id {sid}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('status'); p.add_argument('dir')
    p = sub.add_parser('init'); p.add_argument('dir'); p.add_argument('--brand', required=True)
    p = sub.add_parser('new-video'); p.add_argument('dir'); p.add_argument('slug')
    p.add_argument('--title'); p.add_argument('--date')
    p = sub.add_parser('set-phase'); p.add_argument('dir'); p.add_argument('video'); p.add_argument('phase'); p.add_argument('status')
    p = sub.add_parser('inventory'); p.add_argument('dir')
    p = sub.add_parser('add-source'); p.add_argument('dir'); p.add_argument('source')
    p.add_argument('--reference', action='store_true'); p.add_argument('--copy-limit-mb', type=float, default=COPY_LIMIT_MB)
    p = sub.add_parser('source-read'); p.add_argument('dir'); p.add_argument('id'); p.add_argument('note')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'status':
            out = status(a.dir)
        elif a.cmd == 'init':
            out = init(a.dir, a.brand)
        elif a.cmd == 'new-video':
            out = new_video(a.dir, a.slug, a.title, a.date)
        elif a.cmd == 'set-phase':
            out = set_phase(a.dir, a.video, a.phase, a.status)
        elif a.cmd == 'add-source':
            out = add_source(a.dir, a.source, a.reference, a.copy_limit_mb)
        elif a.cmd == 'source-read':
            out = source_read(a.dir, a.id, a.note)
        else:
            if not os.path.isdir(a.dir):
                raise Refuse(f'{a.dir} is not a directory')
            out = inventory(a.dir)
    except Refuse as e:
        print(json.dumps(dict(error=str(e)), ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
