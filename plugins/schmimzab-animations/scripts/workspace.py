#!/usr/bin/env python3
"""Brand workspace tool for schmimzab-animations (stdlib only).

    workspace.py status <dir>                              what is at <dir>, as JSON
    workspace.py init <dir> --brand "<name>"               scaffold a brand workspace
    workspace.py new-video <dir> <slug> [--title T] [--date YYYY-MM-DD]
    workspace.py set-phase <dir> <video-dir-name> <phase> <status>
    workspace.py add-source <dir> <path-or-url>                 log an artifact the owner supplied (never copied)
    workspace.py source-read <dir> <id> "<note>"            mark a logged source as read
    workspace.py add-clip <dir> <file> --id NAME --role theme|chime|sting|effect|line --rights "<who may use it, per whom>"
                          [--from S] [--to S]              copy or cut an approved audio clip into the brand (needs ffmpeg)
    workspace.py set-outputs <dir> <video-dir-name> --main SHAPE[:look] [--variant "format=portrait,silent"]...
    workspace.py save-character <dir> <name> --file settings.json [--note TEXT] [--real-person --consent TEXT]
    workspace.py observe <dir> <key> --value JSON --source TEXT        hold a finding until the owner answers
    workspace.py confirm <dir> <key> --scope always|ask|video|no [--video V] [--value JSON]
    workspace.py export-character <dir> <name> <new folder>           a character as a bundle to hand over
    workspace.py import-character <dir> <bundle folder>
    workspace.py inventory <dir> [--full]                  list a folder's material by kind (--full: every file)

Nothing here overwrites an existing file. `inventory` and `status` never write.
The layout and field meanings are documented in references/workspace-spec.md.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import wave

SCHEMA = 1
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from engine.timeline import SOUND_KEYS, TRANSITIONS, TimelineError, transition_style  # noqa: E402  (stdlib)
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
          '5-first-draft', '6-polish']
SHAPES = ('landscape', 'portrait', 'square')
HEIGHTS = (360, 480, 540, 720)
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
    ('videos', '(read, not kept)', 'read the latest cut of each; extract stills and logos'),
    ('example-images', '(reference only)', 'storyboards, option sheets and key frames; copy only if still useful'),
    ('other', '(unclassified)', 'look before deciding'),
]
IMG = {'.png', '.jpg', '.jpeg', '.svg', '.webp', '.gif'}
VIDEO_EXT = {'.mp4', '.mov', '.webm', '.m4v', '.avi', '.mkv'}
AUDIO_EXT = {'.mp3', '.wav', '.m4a', '.aiff', '.flac', '.ogg'}
SOURCE_KINDS = [
    ('video', VIDEO_EXT),
    ('audio', AUDIO_EXT),
    ('image', IMG | {'.heic', '.tif', '.tiff', '.bmp'}),
    ('document', {'.pdf', '.md', '.txt', '.rtf', '.doc', '.docx', '.ppt', '.pptx', '.key', '.pages', '.html', '.htm', '.json', '.csv'}),
    ('font', {'.ttf', '.otf', '.woff', '.woff2'}),
]


def classify(rel):
    low = rel.lower().replace(os.sep, '/')
    base = low.rsplit('/', 1)[-1]
    ext = os.path.splitext(base)[1]
    parts = low.split('/')
    if ext in ('.ttf', '.otf', '.woff', '.woff2'):
        return 'fonts'
    if ext in VIDEO_EXT:
        return 'videos'
    if ext in AUDIO_EXT:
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


def inventory(path, full=False):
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
            if full:
                buckets[-1]['files'] = found[key]
    return dict(path=os.path.abspath(path), files=total, brands_found=sorted(set(brands)), buckets=buckets,
                note='Inventory only. Nothing was copied. The command reads what it needs; anything kept in the workspace is extracted or agreed first.')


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
               next_phase=nxt, unfilled=unfilled, overrides=st.get('overrides', []),
               main=st.get('main'), variants=st.get('variants'))
    # videos made before variants moved to intake had a seventh phase; report it, never rewrite it
    old = (st.get('phases', {}).get('7-variants') or {}).get('status')
    if old not in (None, 'approved', 'skipped'):
        out['legacy_variants_phase'] = old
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
    try:
        pending = sorted(read_json(bp).get('observed') or {})
    except (ValueError, OSError, AttributeError, TypeError):
        pending = []
    out['config'] = dict(present=present, missing=missing, unfilled=unfilled, brand_json_gaps=brand_gaps, counts=assets,
                         awaiting_confirmation=pending)
    try:
        out['sources'] = [dict(id=e.get('id'), kind=e.get('kind'), mode=e.get('mode'), origin=e.get('origin'),
                               exists=None if e.get('mode') == 'url' else os.path.exists(e.get('origin') or ''),
                               read=bool(e.get('read')))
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


def video_state(ws, video):
    """(path, contents) of a video's state.json."""
    if not video or not VIDEO_DIR_RE.match(video):
        raise Refuse('video must be a folder name under videos/, e.g. 2026-01-31-what-is-it')
    sp = os.path.join(ws, 'videos', video, 'state.json')
    if not os.path.isfile(sp):
        raise Refuse(f'no state.json for videos/{video}')
    try:
        return sp, read_json(sp)
    except (ValueError, OSError) as e:
        raise Refuse(f'videos/{video}/state.json is not usable: {e}')


def set_phase(path, video, phase, st):
    path = require_workspace(path)
    if phase not in PHASES:
        raise Refuse(f'phase must be one of: {", ".join(PHASES)}')
    if st not in STATUSES:
        raise Refuse(f'status must be one of: {", ".join(STATUSES)}')
    sp, data = video_state(path, video)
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


def add_source(path, src):
    """Log an artifact by its path or link. The artifact is never copied, moved or changed."""
    ws = require_workspace(path)
    log = load_sources(ws)
    items = log.setdefault('sources', [])
    nid = max([e.get('id', 0) for e in items] or [0]) + 1
    src = src.strip()
    entry = dict(id=nid, kind='website', mode='url', origin=src, size=None, sha256=None, added=today(), read=None, note='')
    if re.match(r'^https?://', src, re.I):
        for e in items:
            if e.get('origin') == src:
                return dict(e, duplicate=True)
    else:
        real = os.path.realpath(os.path.expanduser(src))
        if not os.path.exists(real):
            raise Refuse(f'{src} does not exist')
        entry.update(mode='reference', origin=real)
        if os.path.isdir(real):
            for e in items:
                if e.get('origin') == real:
                    return dict(e, duplicate=True)
            entry.update(kind='folder', note='run inventory on it, then log the files that are read')
        else:
            digest = sha256_of(real)
            for e in items:
                if e.get('sha256') == digest:
                    return dict(e, duplicate=True)
            entry.update(kind=source_kind(real), size=os.path.getsize(real), sha256=digest)
    items.append(entry)
    save_sources(ws, log)
    return entry


CLIP_ROLES = ('theme', 'chime', 'sting', 'effect', 'line')
RESERVED_CLIPS = ('calm', 'bright', 'steady')               # the built-in music styles


def add_clip(path, src, cid, role, rights, start=None, end=None):
    """Copy an approved clip, or a cut of one, into the brand's audio. The source is not changed."""
    ws = require_workspace(path)
    if not SLUG_RE.match(cid) or cid in RESERVED_CLIPS:
        raise Refuse(f'the clip name must be lowercase words with hyphens, and not {", ".join(RESERVED_CLIPS)}')
    if role not in CLIP_ROLES:
        raise Refuse(f'role must be one of: {", ".join(CLIP_ROLES)}')
    if not rights.strip():
        raise Refuse('--rights must say who may use this audio and who confirmed it')
    real = os.path.realpath(os.path.expanduser(src))
    if not os.path.isfile(real):
        raise Refuse(f'{src} is not a file')
    for value in (start, end):
        if value is not None and not 0 <= value < 86400:
            raise Refuse('--from and --to are seconds from the start of the file')
    if end is not None and end <= (start or 0):
        raise Refuse('--to must be after --from')
    folder = os.path.join(ws, 'config', 'assets', 'audio')
    index = os.path.join(folder, 'clips.json')
    try:
        data = read_json(index) if os.path.exists(index) else dict(schema=SCHEMA, clips=[])
        used = [c['id'] for c in data['clips']]
    except (ValueError, OSError, KeyError, TypeError) as e:
        raise Refuse(f'config/assets/audio/clips.json is not usable: {e}')
    target = os.path.join(folder, f'{cid}.wav')
    if cid in used or os.path.exists(target):
        raise Refuse(f'there is already a clip named {cid}; choose another name')
    import video_frames                                     # stdlib; finds the ffmpeg binary
    try:
        ffmpeg = video_frames.tool('ffmpeg')
    except video_frames.Fail:
        raise Refuse('ffmpeg is not installed; audio clips cannot be added')
    os.makedirs(folder, exist_ok=True)
    cut = (['-ss', str(start)] if start is not None else []) + (['-to', str(end)] if end is not None else [])
    p = subprocess.run([ffmpeg, '-nostdin', '-n', '-loglevel', 'error', *cut, '-i', real, '-vn', '-ac', '2',
                        '-ar', '48000', '-c:a', 'pcm_s16le', target], capture_output=True, text=True)
    seconds = 0.0
    if p.returncode == 0:
        with wave.open(target) as w:
            seconds = w.getnframes() / w.getframerate()
    if seconds < 0.05:
        if os.path.exists(target):
            os.unlink(target)                               # only the file this call made
        raise Refuse(f'no audio could be taken from {src}: {p.stderr[-300:] or "the cut is empty"}')
    entry = dict(id=cid, role=role, file=f'{cid}.wav', seconds=round(seconds, 3), sha256=sha256_of(target),
                 source=real, cut=None if start is None and end is None else [start, end],
                 rights=rights.strip(), added=today())
    data['clips'].append(entry)
    write_json(index, data, new=False)
    return entry


def parse_variant(spec, main):
    """"format=portrait,silent" -> a variant record. What is not named is the same as the main video."""
    v = dict(format=main['format'], look=main['look'], height=None, silent=False)
    for part in filter(None, (p.strip() for p in spec.split(','))):
        key, _, value = part.partition('=')
        if key == 'silent' and not value:
            v['silent'] = True
        elif key == 'format' and value in SHAPES:
            v['format'] = value
        elif key == 'look' and SLUG_RE.match(value):
            v['look'] = value
        elif key == 'height' and value.isdigit() and int(value) in HEIGHTS:
            v['height'] = int(value)
        else:
            raise Refuse(f'a variant is made of format={"|".join(SHAPES)}, look=NAME, '
                         f'height={"|".join(map(str, HEIGHTS))} and silent; not {part!r}')
    if v == dict(main, height=None, silent=False):
        raise Refuse(f'variant {spec!r} is the same as the main video')
    bits = [v['format'], v['look'], f'{v["height"]}p' if v['height'] else None, 'silent' if v['silent'] else None]
    return dict(id='-'.join(b for b in bits if b), **v)


def set_outputs(path, video, main, variants):
    """Record what a video is delivered as: the main version and every variant (an empty list means none)."""
    path = require_workspace(path)
    sp, state = video_state(path, video)
    shape, _, look = main.partition(':')
    if shape not in SHAPES or (look and not SLUG_RE.match(look)):
        raise Refuse(f'--main is a shape ({", ".join(SHAPES)}), optionally followed by :look')
    chosen = dict(format=shape, look=look or None)
    records = [parse_variant(v, chosen) for v in variants]
    if len({r['id'] for r in records}) != len(records):
        raise Refuse('two variants are the same')
    state.update(main=chosen, variants=records, updated=today())
    write_json(sp, state, new=False)
    return dict(video=f'videos/{video}', main=chosen, variants=records)


def save_character(path, name, file, note=None, consent=None, real_person=False):
    """Make `file` the character's settings, keeping the earlier version. A real person needs consent."""
    ws = require_workspace(path)
    if not SLUG_RE.match(name):
        raise Refuse('a character name is lowercase words with hyphens')
    try:
        spec = read_json(os.path.expanduser(file))
    except (ValueError, OSError) as e:
        raise Refuse(f'cannot read the settings file: {e}')
    if not isinstance(spec, dict) or not spec:
        raise Refuse('the settings file must hold one JSON object of character settings')
    folder = os.path.join(ws, 'config', 'characters', name)
    current = os.path.join(folder, 'character.json')
    agreed = os.path.join(folder, 'consent.json')
    if real_person and not os.path.isfile(agreed) and not (consent or '').strip():
        raise Refuse('a character made from a real person needs --consent: who agreed, who says so, for what use')
    os.makedirs(folder, exist_ok=True)
    kept = None
    if os.path.isfile(current):
        versions = os.path.join(folder, 'versions')
        os.makedirs(versions, exist_ok=True)
        used = [int(e[1:]) for e in os.listdir(versions) if re.match(r'^v\d+$', e)]
        kept = os.path.join(versions, f'v{max(used or [0]) + 1}')
        os.makedirs(kept)
        with open(current, 'rb') as fh:
            earlier = fh.read()
        with open(os.path.join(kept, 'character.json'), 'xb') as fh:
            fh.write(earlier)
    write_json(current, spec, new=False)
    if (consent or '').strip():
        record = read_json(agreed) if os.path.isfile(agreed) else []
        record.append(dict(recorded=today(), consent=consent.strip()))
        write_json(agreed, record, new=False)
    if (note or '').strip():
        with open(os.path.join(folder, 'notes.md'), 'a', encoding='utf-8') as fh:
            fh.write(f'- {today()}: {note.strip()}\n')
    return dict(character=name, saved=os.path.relpath(current, ws),
                earlier_version=kept and os.path.relpath(kept, ws), real_person=os.path.isfile(agreed))


LEARNED_DEFAULTS = ('energy', 'orientation', 'variants', 'opening_card', 'end_card', 'sound', 'music')
SCOPES = ('always', 'ask', 'video', 'no')


def learned_key(key):
    if not re.match(r'^[a-z0-9_]+(\.[a-z0-9_-]+)*$', key):
        raise Refuse('a finding is named in lowercase words joined by dots, e.g. transitions.wipe or motion.arrivals')
    return key


def brand_file(ws):
    path = os.path.join(ws, 'config', 'brand.json')
    try:
        return path, read_json(path)
    except (ValueError, OSError) as e:
        raise Refuse(f'config/brand.json is not usable: {e}')


def observe(path, key, value, source):
    """Hold something read from the brand's material until the owner says what it is. Nothing is applied."""
    ws = require_workspace(path)
    learned_key(key)
    try:
        value = json.loads(value)
    except ValueError:
        raise Refuse('--value must be JSON, e.g. 120, "high" or {"angle": 45}')
    if not source.strip():
        raise Refuse('--source must say where this was read and how sure it is')
    bp, brand = brand_file(ws)
    if not isinstance(brand.get('observed'), dict):
        brand['observed'] = {}
    brand['observed'][key] = dict(value=value, source=source.strip(), added=today())
    write_json(bp, brand, new=False)
    return dict(key=key, pending=sorted(brand['observed']))


def confirm(path, key, scope, video=None, value=None):
    """Record the owner's answer about a pending finding: always the brand, ask each video, this video
    only, or not at all."""
    ws = require_workspace(path)
    learned_key(key)
    if scope not in SCOPES:
        raise Refuse(f'--scope must be one of: {", ".join(SCOPES)}')
    bp, brand = brand_file(ws)
    pending = (brand.get('observed') or {}).get(key)
    if pending is None:
        raise Refuse(f'nothing pending is called {key}')
    if value is not None:
        try:
            pending = dict(pending, value=json.loads(value))       # the owner corrected it
        except ValueError:
            raise Refuse('--value must be JSON')
    v = pending['value']
    where = 'dropped'
    head, _, rest = key.partition('.')
    if scope == 'always' and head == 'transitions' and rest in TRANSITIONS[1:]:
        try:                                        # refuse now what a render would refuse later
            if not isinstance(v, dict) or not v or transition_style(v, rest, key).keys() != v.keys():
                raise Refuse(f'{key} takes an object of angle, color, band and reverse')
        except TimelineError as e:
            raise Refuse(str(e))
    if scope == 'always' and head == 'sound' and rest in SOUND_KEYS:
        number = rest == 'clips_over_music_db'
        if isinstance(v, bool) or not isinstance(v, (int, float) if number else str):
            raise Refuse(f'{key} takes a {"number" if number else "name"}')
    if scope == 'video':
        if not video:
            raise Refuse('--video names the video this applies to; with none yet, leave the finding pending')
        sp, state = video_state(ws, video)
        state.setdefault('overrides', []).append(dict(field=key, value=v, scope='one-off', date=today(),
                                                      reason=pending['source']))
        state['updated'] = today()
        write_json(sp, state, new=False)
        where = f'videos/{video}/state.json overrides'
    elif scope in ('always', 'ask'):
        policy = 'permanent' if scope == 'always' else 'ask-each-run'
        if key in LEARNED_DEFAULTS:
            entry = dict(value=v if scope == 'always' else None, policy=policy)
            if scope == 'ask':
                entry['default'] = v
            brand.setdefault('video_defaults', {})[key] = entry
            where = f'brand.json video_defaults.{key}'
        elif scope == 'always' and head == 'transitions' and rest in TRANSITIONS[1:]:
            brand.setdefault('transitions', {})[rest] = v
            where = f'brand.json transitions.{rest}'
        elif scope == 'always' and head == 'sound' and rest in SOUND_KEYS:
            brand.setdefault('sound', {})[rest] = v
            where = f'brand.json sound.{rest}'
        else:
            brand.setdefault('learned', {})[key] = dict(value=v, policy=policy, source=pending['source'], confirmed=today())
            where = f'brand.json learned.{key}'
    brand.setdefault('provenance', {})[key] = f'{pending["source"]}; owner answered "{scope}" {today()}'
    del brand['observed'][key]
    write_json(bp, brand, new=False)
    return dict(key=key, scope=scope, recorded=where, pending=sorted(brand['observed']))


BUNDLE = 'character-bundle.json'
BUNDLE_FILES = ('character.json', 'consent.json', 'notes.md', 'sheet.png')


def export_character(path, name, target):
    """Copy one character into a new folder that can be handed to another workspace."""
    ws = require_workspace(path)
    folder = os.path.join(ws, 'config', 'characters', name)
    if not SLUG_RE.match(name) or not os.path.isfile(os.path.join(folder, 'character.json')):
        raise Refuse(f'there is no character {name!r}')
    target = os.path.abspath(os.path.expanduser(target))
    if os.path.exists(target) and (not os.path.isdir(target) or os.listdir(target)):
        raise Refuse(f'{target} must be a new or empty folder')
    os.makedirs(target, exist_ok=True)
    sheets = sorted((int(m[1]), e) for e in os.listdir(folder) for m in [re.match(r'^sheet-v(\d+)\.png$', e)] if m)
    copied = []
    for to in BUNDLE_FILES:
        origin = os.path.join(folder, sheets[-1][1] if to == 'sheet.png' and sheets else to)
        if os.path.isfile(origin):
            with open(origin, 'rb') as src, open(os.path.join(target, to), 'xb') as dst:
                dst.write(src.read())
            copied.append(to)
    write_json(os.path.join(target, BUNDLE), dict(schema=SCHEMA, name=name, exported=today(), files=copied,
                                                  real_person='consent.json' in copied))
    return dict(bundle=target, name=name, files=copied + [BUNDLE])


def import_character(path, bundle):
    """Add a character from a bundle folder, as it is. An existing character is never replaced."""
    ws = require_workspace(path)
    bundle = os.path.abspath(os.path.expanduser(bundle))
    for entry in (BUNDLE,) + BUNDLE_FILES:
        if os.path.islink(os.path.join(bundle, entry)):
            raise Refuse(f'{entry} in the bundle is a link; a bundle holds plain files')
    try:
        info = read_json(os.path.join(bundle, BUNDLE))
        name, real = info['name'], bool(info.get('real_person'))
        spec = read_json(os.path.join(bundle, 'character.json'))
    except (ValueError, OSError, KeyError, TypeError) as e:
        raise Refuse(f'{bundle} is not a character bundle: {e}')
    if not isinstance(name, str) or not SLUG_RE.match(name) or not isinstance(spec, dict):
        raise Refuse(f'{bundle} has a bad character name or settings')
    folder = os.path.join(ws, 'config', 'characters', name)
    if os.path.exists(os.path.join(folder, 'character.json')):
        raise Refuse(f'there is already a character named {name}; change it with save-character')
    if real and not os.path.isfile(os.path.join(bundle, 'consent.json')):
        raise Refuse('the bundle is of a real person but has no consent record')
    if os.path.isdir(folder) and entries(folder):
        raise Refuse(f'config/characters/{name} already holds files; move them or save the character with save-character')
    os.makedirs(folder, exist_ok=True)
    added = []
    for entry in BUNDLE_FILES:
        origin = os.path.join(bundle, entry)
        if os.path.isfile(origin):
            to = 'sheet-v1.png' if entry == 'sheet.png' else entry
            with open(origin, 'rb') as src, open(os.path.join(folder, to), 'xb') as dst:
                dst.write(src.read())
            added.append(to)
    return dict(character=name, added=added, real_person=real,
                next='add the name to brand.json "characters"; drawing the sheet again checks the settings')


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
    p = sub.add_parser('set-outputs'); p.add_argument('dir'); p.add_argument('video'); p.add_argument('--main', required=True)
    p.add_argument('--variant', action='append', default=[])
    p = sub.add_parser('save-character'); p.add_argument('dir'); p.add_argument('name'); p.add_argument('--file', required=True)
    p.add_argument('--note'); p.add_argument('--consent'); p.add_argument('--real-person', action='store_true')
    p = sub.add_parser('observe'); p.add_argument('dir'); p.add_argument('key'); p.add_argument('--value', required=True)
    p.add_argument('--source', required=True)
    p = sub.add_parser('confirm'); p.add_argument('dir'); p.add_argument('key'); p.add_argument('--scope', required=True)
    p.add_argument('--video'); p.add_argument('--value')
    p = sub.add_parser('export-character'); p.add_argument('dir'); p.add_argument('name'); p.add_argument('target')
    p = sub.add_parser('import-character'); p.add_argument('dir'); p.add_argument('bundle')
    p = sub.add_parser('inventory'); p.add_argument('dir'); p.add_argument('--full', action='store_true')
    p = sub.add_parser('add-source'); p.add_argument('dir'); p.add_argument('source')
    p = sub.add_parser('source-read'); p.add_argument('dir'); p.add_argument('id'); p.add_argument('note')
    p = sub.add_parser('add-clip'); p.add_argument('dir'); p.add_argument('file'); p.add_argument('--id', required=True)
    p.add_argument('--role', required=True); p.add_argument('--rights', required=True)
    p.add_argument('--from', dest='start', type=float); p.add_argument('--to', dest='end', type=float)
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
        elif a.cmd == 'set-outputs':
            out = set_outputs(a.dir, a.video, a.main, a.variant)
        elif a.cmd == 'save-character':
            out = save_character(a.dir, a.name, a.file, a.note, a.consent, a.real_person)
        elif a.cmd == 'observe':
            out = observe(a.dir, a.key, a.value, a.source)
        elif a.cmd == 'confirm':
            out = confirm(a.dir, a.key, a.scope, a.video, a.value)
        elif a.cmd == 'export-character':
            out = export_character(a.dir, a.name, a.target)
        elif a.cmd == 'import-character':
            out = import_character(a.dir, a.bundle)
        elif a.cmd == 'add-source':
            out = add_source(a.dir, a.source)
        elif a.cmd == 'add-clip':
            out = add_clip(a.dir, a.file, a.id, a.role, a.rights, a.start, a.end)
        elif a.cmd == 'source-read':
            out = source_read(a.dir, a.id, a.note)
        else:
            if not os.path.isdir(a.dir):
                raise Refuse(f'{a.dir} is not a directory')
            out = inventory(a.dir, a.full)
    except Refuse as e:
        print(json.dumps(dict(error=str(e)), ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
