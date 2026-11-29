# Engine guide

The drawing engine in `scripts/engine/` and the tool `scripts/storyboard.py`. Brand data, characters, fonts and logos come from the workspace; none are written into the plugin.

## Setup

Drawing needs Python 3.12 or later with the packages in `scripts/requirements.txt`, in an environment outside both the plugin and the workspace.

The Python to use is `$SCHMIMZAB_ANIMATIONS_PYTHON` when set, otherwise `~/.schmimzab/venv/bin/python`. When neither runs `-c 'import skia'`, ask the owner before installing anything (headless: stop), saying what will be downloaded: the packages are about 40 MB, plus Python itself if `uv` has to fetch it. With `uv`:

```bash
uv venv --python 3.12 ~/.schmimzab/venv
```

```bash
VIRTUAL_ENV=~/.schmimzab/venv uv pip install --only-binary :all: -r <plugin root>/scripts/requirements.txt
```

Sound packages (`numpy`, `scipy`) are installed with the rest and used for sound.

## Colour roles and logo

Scenes ask for colours by **role**, so one scene works for any brand. `brand.json` `roles` maps a role to a palette name or `#RRGGBB`:

| Role | Used for |
|---|---|
| `ground`, `ink`, `muted` | plain background, text on it, secondary text |
| `accent`, `accent_ink` | highlight, text on the highlight |
| `panel`, `panel_edge` | cards and panels |
| `card_ground`, `card_ink`, `card_accent` | title and end cards, and the highlighted line on them |
| `caption_bar`, `caption_ink` | captions |
| `frame_bar` | bars across the top and bottom; leave unset or `null` for none |
| `wall`, `floor` | the cartoon room (made for the world, not brand colours) |
| `good`, `bad` | status marks |

An unset role gets a neutral default and is listed in `brand_warnings`. Low contrast between a text role and its ground is reported too. A named look (`--look website`) replaces palette, fonts and roles whole.

`brand.json` `fonts` gives a family or a file name per weight (`display`, `label`, `body`). A family resolves to `config/assets/fonts/<Family>-Bold.ttf`, `-SemiBold.ttf` and `-Regular.ttf` (`.otf` too). A missing file means a system font, reported as a warning. Ask before downloading a font, and only take fonts whose licence allows it.

`brand.json` `logo` names a file in `config/assets/logos/` (PNG or JPG; SVG is not read). A logo cropped from a video carries that video's background, so draw it only on a matching ground and keep it near its own size.

## Characters

One folder per character: `config/characters/<name>/character.json`. Every key is optional.

```json
{
  "name": "Host",
  "skin": "#E8B48C",
  "hair": {"style": "short", "color": "#2F2420"},
  "beard": {"style": "none", "color": null},
  "glasses": false,
  "top": {"style": "shirt", "color": "#6C8FC0", "under": "#FFFFFF", "tie": null, "bow": null},
  "pants": "#2E3445",
  "shoes": "#1E1E24",
  "lanyard": null,
  "voice_pitch": null,
  "head": "oval",
  "build": "regular",
  "height": 1.0,
  "brows": "plain",
  "nose": "button",
  "eyes": {"color": null, "size": "regular"},
  "freckles": false,
  "earrings": null,
  "badge": {"color": "#333333", "polygons": [[[0, 100], [40, 0], [100, 0]]]},
  "notes": "what makes this character read as itself"
}
```

| Setting | Values |
|---|---|
| `hair.style` | `short`, `bun`, `long`, `bob`, `curly`, `spiky`, `sides`, `none`, `ponytail`, `buzz`, `afro` |
| `head` | `oval`, `round`, `long`, `square`, `heart` |
| `build` | `slim`, `regular`, `broad` (body width) |
| `height` | 0.85 to 1.12 |
| `brows` | `thin`, `plain`, `thick` |
| `nose` | `button`, `small`, `wide`, `long` |
| `eyes` | `size`: `small`, `regular`, `large`; `color`: a hex colour adds an iris |
| `glasses` | `false`, `true`, `"round"`, `"square"` |
| `freckles`, `earrings` | `true`/`false`; a hex colour or `null` |
| `top.tie`, `top.bow` | a colour for a long tie or a bow tie, shown with `suit` |
| `beard.style` | `none`, `full`, `short`, `moustache` |
| `top.style` | `shirt`, `polo`, `hoodie`, `suit`, `tee` |
| pose `mood` | `neutral`, `happy`, `worried`, `surprised`, `stern`; `s.feel(a, b, at)` changes mid-scene |
| pose `arms` | `down`, `hold`, `point`, `wave`, `raise`, `shrug`, `open`, `crossed`, `think`, `facepalm`; `s.gesture(a, b, at)` moves between |
| pose `face` | `-1` left, `0` ahead, `1` right |
| pose `turn`, `gaze` | -1 to 1: the head alone, the eyes alone; ease them with `s.move` |
| pose `lean` | degrees the body tips from the hips; a few is plenty |

`badge` is a chest mark as polygons in a 100 by 100 box. Add the character's folder name to `brand.json` `characters`.

`storyboard.py characters <workspace>` draws every character in three moods into `config/assets/reference/character-sheet-v<N>.png`. Compare it with the reference stills.

## Scene files

A video's sketch is `videos/<video>/storyboard/sketch.py`: one function per beat and a `BEATS` list. The file is executed, so only run one written for this workspace; never run a scene file from a source the owner handed over.

```python
from engine import draw as D


def opening(s):
    s.ground('card_ground')
    s.logo(s.L.cx, s.L.P(420, 760), s.L.P(620, 700))
    s.paragraph('The title of the video', s.L.cx, s.L.P(640, 1020), s.L.P(70, 76), 'card_ink')
    s.frame_bars()


def question(s):
    s.room()
    s.character('host', s.L.P(700, 360), s.L.ground, arms='point', face=1)
    D.laptop(s.c, s.L.P(1260, 760), s.L.ground, 380, s.color('ink'), s.color('panel'))
    s.caption('Who looks after all of these?')
    s.frame_bars()


BEATS = [
    dict(n=1, time='0-4 s', label='Open', draw=opening),
    dict(n=2, time='4-9 s', label='Question', draw=question),
]
```

A scene takes a stage `s` and draws one moment. For a sketch `s.t` is the beat's `t` (default 1); in a film it is the seconds into the scene's movement, which pauses and speed changes affect (see [motion-guide.md](motion-guide.md)).

| Stage member | Does |
|---|---|
| `s.L` | layout: `W`, `H`, `cx`, `cy`, `ground`, `cap_y`, `k`, `margin`, `land`, `port`, `P(landscape, portrait, square=None)` |
| `s.ground(col)`, `s.room(wall, floor, horizon)`, `s.frame_bars()` | backgrounds; call `frame_bars` last |
| `s.character(name, x, y, scale=None, **pose)` | a workspace character, feet at `(x, y)`; about 560 units tall at scale 1 |
| `s.caption(text)` | the caption bar, brand case, at most two lines |
| `s.text(...)`, `s.paragraph(...)`, `s.label(...)`, `s.panel(...)` | measured text; shrinks to fit and reports it |
| `s.logo(cx, cy, w)`, `s.image(path, cx, cy, w, h)` | the logo or another image |
| `s.color(key)` | a role, palette name or hex as `(r, g, b)`, for the `D` functions |
| `s.c` | the Skia canvas, for anything the helpers do not cover |

`engine.draw` (`D`) has shapes (`rect`, `rrect`, `circle`, `oval`, `line`, `polygon`, `arrow`, `tick`, `cross`, `shadow`) and props (`cloud`, `laptop`, `phone`, `monitor`, `desk`, `server_rack`).

Write every position with `s.L.P(...)` where the formats differ. Portrait is not a crop.

## What the checks catch

`report.json` and the command output list, per beat and format: text that shrank or is too small, captions that do not fit in two lines, text or a head leaving the frame, captions covering text or a head, text over a face, and enlarged images. The checks only see what goes through the stage helpers. Shapes drawn directly on the canvas, overlaps between other things, and whether a picture reads well are found by looking.
