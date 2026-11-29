"""Load a brand from its workspace: colours by role, fonts, logo. Nothing about any brand is written here."""
import json
import os

import skia

from .draw import EngineError, contrast, rgb
from .timeline import STYLE_KEYS, TimelineError, transition_style

# Neutral stand-ins for any role the workspace does not set. Using one is reported as a warning.
DEFAULT_ROLES = {
    'ground': '#F4F4F2', 'ink': '#1A1A1E', 'muted': '#6B6B73', 'accent': '#4A6FD0', 'accent_ink': '#FFFFFF',
    'panel': '#FFFFFF', 'panel_edge': '#C9C9D1', 'card_ground': '#15151A', 'card_ink': '#FFFFFF', 'card_accent': '#9DB4F0',
    'caption_bar': '#15151A', 'caption_ink': '#FFFFFF', 'frame_bar': None,
    'wall': '#E9E9EC', 'floor': '#D2D2D8', 'good': '#2F9E63', 'bad': '#C24545',
}
WEIGHTS = {'display': 'Bold', 'label': 'SemiBold', 'body': 'Regular'}
FONT_EXT = ('.ttf', '.otf')


class Brand:
    def __init__(self, data, workspace, look=None):
        self.workspace = workspace
        self.look = look
        self.warnings = []
        self.images = {}                # decoded once, because a film draws them every frame
        if look:
            looks = data.get('looks') or {}
            if look not in looks:
                raise EngineError(f'no look named {look!r}; the workspace has: {", ".join(looks) or "none"}')
            # a named look replaces colours and fonts whole, so two looks never blend
            data = dict(data, palette=looks[look].get('palette') or {}, fonts=looks[look].get('fonts') or {},
                        roles=looks[look].get('roles') or {}, world_palette=looks[look].get('world_palette') or {},
                        transitions=looks[look].get('transitions', data.get('transitions')))
        self.data = data
        # how this brand's transitions look: {"wipe": {"angle": 30, "color": "accent", "band": 240}}
        self.transitions = {}
        given = data.get('transitions') or {}
        if not isinstance(given, dict) or set(given) - {'slide', 'wipe', 'iris', 'dissolve'}:
            raise EngineError('brand.json "transitions" is an object keyed by slide, wipe, iris or dissolve')
        for kind, value in given.items():
            if not isinstance(value, dict) or set(value) - set(STYLE_KEYS):
                raise EngineError(f'brand.json transitions "{kind}" takes {", ".join(STYLE_KEYS)}')
            try:
                self.transitions[kind] = transition_style(value, kind, f'brand.json transitions {kind}')
            except TimelineError as e:
                raise EngineError(str(e))
        self.name = data.get('name', '')
        self.lines = data.get('lines') or ([self.name] if self.name else [])
        self.tagline = data.get('tagline', '')
        self.url = data.get('url', '')
        self.handles = data.get('handles') or {}
        self.captions_case = data.get('captions_case') or 'sentence'
        self.palette = dict(data.get('world_palette') or {})
        self.palette.update(data.get('palette') or {})
        for name, value in self.palette.items():
            rgb(value)
        roles = data.get('roles') or {}
        unknown = sorted(set(roles) - set(DEFAULT_ROLES))
        if unknown:
            self.warnings.append(f'unknown colour roles ignored: {", ".join(unknown)}')
        self.roles = {}
        missing = []
        for role, default in DEFAULT_ROLES.items():
            if role in roles:
                value = roles[role]
                if value is None and role != 'frame_bar':
                    raise EngineError(f'colour role {role} cannot be null; only frame_bar can')
                if value in DEFAULT_ROLES and value not in self.palette:
                    raise EngineError(f'colour role {role} must name a palette colour or #RRGGBB, not the role {value!r}')
                self.roles[role] = None if value is None else self.color(value)
            else:
                self.roles[role] = None if default is None else rgb(default)
                if default is not None:
                    missing.append(role)
        if missing:
            self.warnings.append(f'colour roles using neutral defaults: {", ".join(missing)}')
        for ink, ground in (('caption_ink', 'caption_bar'), ('card_ink', 'card_ground'), ('ink', 'ground'),
                            ('card_accent', 'card_ground'), ('accent_ink', 'accent')):
            ratio = contrast(self.roles[ink], self.roles[ground])
            if ratio < 3.0:
                self.warnings.append(f'low contrast {ratio:.1f}:1 between {ink} and {ground}')
        self._faces = {}
        self.font_files = {w: self._font_file(w) for w in WEIGHTS}
        logo = data.get('logo') or ''
        self.logo_path = None
        if logo:
            p = os.path.join(workspace, 'config', 'assets', 'logos', os.path.basename(logo))
            if not logo.lower().endswith(('.png', '.jpg', '.jpeg')):
                self.warnings.append(f'logo must be PNG or JPG, so the name is drawn as text: {logo}')
            elif os.path.isfile(p):
                self.logo_path = p
            else:
                self.warnings.append(f'logo file not found in assets/logos: {logo}')
        else:
            self.warnings.append('no logo set; the name is drawn as text')

    @classmethod
    def load(cls, workspace, look=None):
        p = os.path.join(workspace, 'config', 'brand.json')
        try:
            with open(p, encoding='utf-8') as fh:
                data = json.load(fh)
        except (OSError, ValueError) as e:
            raise EngineError(f'cannot read {p}: {e}')
        return cls(data, os.path.abspath(workspace), look)

    def color(self, key):
        """A role name, a palette name or '#RRGGBB' -> (r, g, b)."""
        if not isinstance(key, str):
            return rgb(key)
        if key.startswith('#'):
            return rgb(key)
        if key in getattr(self, 'roles', {}) and self.roles[key] is not None:
            return self.roles[key]
        if key in self.palette:
            return rgb(self.palette[key])
        if key in DEFAULT_ROLES and DEFAULT_ROLES[key]:
            return rgb(DEFAULT_ROLES[key])
        raise EngineError(f'unknown colour {key!r}: not a role, a palette name or #RRGGBB')

    def _font_file(self, weight):
        value = (self.data.get('fonts') or {}).get(weight) or ''
        if not value:
            self.warnings.append(f'no {weight} font set; a system font is used')
            return None
        fdir = os.path.join(self.workspace, 'config', 'assets', 'fonts')
        names = [value] if value.lower().endswith(FONT_EXT) else [
            f'{stem}-{WEIGHTS[weight]}{ext}' for stem in (value, value.replace(' ', '')) for ext in FONT_EXT]
        for n in names:
            p = os.path.join(fdir, os.path.basename(n))
            if os.path.isfile(p):
                return p
        self.warnings.append(f'{weight} font {value!r} not in assets/fonts (looked for {names[0]}); a system font is used')
        return None

    def typeface(self, weight):
        if weight not in WEIGHTS:
            raise EngineError(f'unknown font weight {weight!r}; use display, label or body')
        if weight not in self._faces:
            p = self.font_files[weight]
            face = skia.Typeface.MakeFromFile(p) if p else None
            if face is None:
                style = skia.FontStyle.Normal() if weight == 'body' else skia.FontStyle.Bold()
                face = skia.Typeface.MakeFromName('Helvetica', style)
            self._faces[weight] = face
        return self._faces[weight]
