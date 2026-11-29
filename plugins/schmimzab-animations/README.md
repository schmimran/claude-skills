# schmimzab-animations

A Claude Code plugin that makes **animated 2D explainer videos** for websites and social media: cut-out cartoon style, captions that carry the story, wordless beep dialogue with moods, original or brand music, and at most one spoken line.

**Status: in development (0.18.3).** Every phase is built, from an empty folder to released films and size variants. Phases 4 to 6 and everything since 0.9 are lightly tested, and character art and movement are deliberately simple.

---

## What It Does

One `/schmimzab-animations` command acts as the producer for one brand. It keeps that brand's **workspace** (a folder on your disk, outside this plugin) accurate, and moves one video at a time through the phases.

| Phase | Name | Status | What happens |
|-------|------|--------|-------------|
| 0 | Assess inputs | built | Reads the workspace: what the config holds, what is blank, which videos exist and where each stands. Recognises a folder of prior-run material and proposes where each piece would go. |
| 0b | Set up a brand | built | For a missing or empty folder: asks once for the brand name and whatever already shows the brand (a website, existing videos, documents, logos), then fills the workspace from them. |
| 1 | Ground truth | built | Lists the gaps *this video* needs, reads the brand's own site (exact colours and fonts from the live CSS, wording, process), researches the topic with citations, and records everything with its source. |
| 2 | Outline | built | Writes themes, a structure, and a beat table (time, beat, caption, what we see, energy, pause). It asks for the video's energy, never its length. Open questions sit inside the outline, each with a proposed default. |
| 3 | Sketch storyboard | built | Draws one still per beat in each format with the brand's colours, fonts and characters, and flags text that does not fit. |
| 4 | Animation storyboard | built | Labelled character options, stills drawn by the real scene code, and three music styles as audio to choose from. |
| 5 | First full draft | built | Animated films with synthesised music, voices and effects; a review pack per round (stills from the film, checks, what changed). |
| 6 | Polish | built | Retiming with the old timeline kept, sound-only options, the variants chosen at intake, and one release with a manifest that refuses open issues or a missing variant. |

Which versions a video needs (the main shape and look, plus variants: other shapes, looks, smaller sizes, silent) is asked with the outline, with the brand's usual set as the proposal. Storyboards and drafts show the main version; the rest are built before release.

---

## Characters

`/schmimzab-character` makes or revises one character on its own: from photos of a real person (with their consent), a reference picture or a description. The owner picks from drawn options; the approved settings, a sheet of every mood and pose and a voice sample are saved in the workspace, earlier versions kept. Photos are never copied.

---

## Quick Start

### Install

```bash
/plugin marketplace add https://github.com/schmimran/claude-skills
```

### First run, new brand

Point it at an empty folder and say what the video is about:

```bash
/schmimzab-animations ~/videos/acme A 60-second explainer on how drop-off works
```

It asks for the brand name and for anything that already shows the brand (earlier videos lead on look and voice), fills the workspace from what you give it, then starts on ground truth. You can put the links and files in the request to skip the question:

```bash
/schmimzab-animations ~/videos/acme Acme Tools. Site: https://example.com, old video ~/Movies/acme-promo.mp4, guide ~/Documents/acme-brand.pdf. Make a 60-second explainer on how drop-off works
```

### Later runs

```bash
/schmimzab-animations ~/videos/acme                       # carry on with the unfinished video
/schmimzab-animations ~/videos/acme --video how-it-works --phase 2
/schmimzab-animations ~/videos/acme --headless Announce the new location
```

| Argument | Meaning |
|---|---|
| workspace path | The brand's folder. Defaults to the current directory when it is a workspace. |
| `--video <slug>` | Which video to work on. |
| `--phase <0-6>` | Enter at this phase. Phase 0 always runs first. |
| `--headless` | Nobody is available to answer: use recorded defaults, stop cleanly at anything that needs a person. |
| anything else | What the video is about, plus any links or files that show the brand. |

---

## The Workspace

One folder per brand. Brands never share one.

```
<workspace>/
  config/
    workspace.json     marker that makes the folder a workspace
    README.md          preferences and standing instructions
    brand.json         names, lines, URL, handles, palette, fonts, video defaults
    style-guide.md     look and voice in words, where each value came from
    learnings.md       dated lessons from past runs
    open-items.md      stand-in content and questions for the owner
    grounding/         brand.md, company.md, people.md, topics/<slug>.md
    assets/            logos/ fonts/ audio/ reference/
    characters/        one folder per established character
    sources/           a log of what you supplied (files are not copied)
  videos/<YYYY-MM-DD>-<slug>/
    state.json  brief.md  outline.md
    storyboard/ animatic/ source/ audio/ renders/ final/ variants/
```

The config fills in as videos need it. Nothing is asked up front beyond the brand name and what already shows the brand. The full field reference is in [references/workspace-spec.md](references/workspace-spec.md).

### Setting up from existing material

| You give | What is taken | How it is treated |
|---|---|---|
| A website | Name, colours and fonts from the live CSS, wording, the customer's process, handles | Exact |
| Documents (PDF, text) | Stated colours and fonts, taglines, voice, people, process | Exact where the document states it |
| Logos and images | The mark described; colours read from SVG, or judged by eye from other images | SVG exact, others approximate |
| Existing videos | Orientation, size, length; from stills: opening, ending, captions, characters, look; estimates of tempo, levels, pauses, camera and pacing | Measurements exact; everything seen or estimated is held until you confirm it |

Approximate values are recorded as unconfirmed until you confirm them. What an old video shows becomes a default to ask about, never a fixed rule. Your files are read where they are: only a log and the extracted assets (logos, reference stills) go into the workspace, and the originals are never changed. Point it at a whole folder and it reads the latest cut of each video plus any logos and documents. Sound cannot be heard by the plugin: it is measured, and you say what the sounds are and which are the brand's.

### Decisions and their scope

Recurring decisions (orientation, variants, energy, sound, music, opening card, end card) are stored in `brand.json` with a policy:

- **permanent**: used without asking.
- **ask each run**: asked every time, with an optional default for headless runs.
- **one-off**: recorded on the video only, not in the brand config.

When a run contradicts the config, the command does what was asked and then asks once which of the three it is.

---

## Agents

| Agent | Phase | Role |
|---|---|---|
| `schmimzab-researcher` | 0b, 1 | `MODE: brand` reads the brand's own site. `MODE: topic` writes a cited brief with claims to soften and flags for the owner. It writes only grounding files; the orchestrator checks its report before recording anything in the config. |
| `schmimzab-artifact-reader` | 0b | Reads local documents, logos, images and videos, and tags every value exact or approximate. No web access. Writes grounding files and holds sound and motion findings for your answer. |
| `schmimzab-character-artist` | any | Draws one round of character options. Never saves. |

## Scripts

`workspace.py` and `video_frames.py` use only the Python standard library. `scripts/workspace.py` does the scaffolding and state changes so they are the same every time:

| Command | Does |
|---|---|
| `status <dir>` | Reports what a folder is and what its config and videos hold. Writes nothing. |
| `init <dir> --brand "<name>"` | Scaffolds a workspace. Refuses an existing workspace or any other non-empty folder. |
| `new-video <dir> <slug>` | Creates a video folder with its state, brief and outline. |
| `set-phase <dir> <video> <phase> <status>` | Updates one phase's status. |
| `inventory <dir> [--full]` | Lists a folder's material by kind with a proposed destination. Writes nothing. |
| `add-source <dir> <path-or-url>` | Logs an artifact you supplied. Copies nothing. |
| `source-read <dir> <id> "<note>"` | Marks a logged source as read. |
| `set-outputs <dir> <video> --main SHAPE --variant ...` | Records the main version and variants. |
| `add-clip <dir> <file> --id N --role R --rights "..."` | Copies or cuts an approved audio clip into the brand. |
| `save-character`, `export-character`, `import-character` | Saves a character (keeping versions), or moves one as a bundle. |
| `observe`, `confirm` | Holds a finding about the brand, then records your answer: always, ask each video, this video, or no. |

`scripts/analyse.py <video> --out <dir>` (drawing environment and `ffmpeg`) estimates tempo, level arc, full stops, picture changes, camera moves and caption timing, and makes half-second sheets.

`scripts/video_frames.py` reads existing videos:

| Command | Does |
|---|---|
| `probe <file>` | Length, size, orientation, frame rate, whether there is sound. |
| `frames <file> --out <dir>` | Evenly spaced stills and a contact sheet. |
| `still <file> --at <s> --out <png>` | One full-resolution still, or a crop of it with `--crop`. |

---

`scripts/storyboard.py` draws with the engine in `scripts/engine/` and needs the drawing environment below:

| Command | Does |
|---|---|
| `render <workspace> <video>` | One still per beat and a sheet per format, in a new `storyboard/sketch-v<N>/`. |
| `characters <workspace>` | A sheet of the workspace's characters. |

Scene files, character settings and colour roles are described in [references/engine-guide.md](references/engine-guide.md).

`scripts/animate.py` makes the films. It needs the drawing environment and `ffmpeg` 5.1 or later:

| Command | Does |
|---|---|
| `init <workspace> <video> [--energy low\|mid\|high]` | Writes `source/scenes.py` and `source/timeline.json` from a sketch version. Never overwrites. |
| `check <workspace> <video>` | Layout faults and captions that are too short or too fast to read, without rendering. |
| `render <workspace> <video>` | A new `renders/draft-v<N>/` of the main version (`--all` adds the variant shapes). `--only 4,7 --from 2` redraws some scenes and reuses the rest. |
| `voice <workspace> <character>` | A character's voice in each mood. |
| `music <workspace> <video> [--draft N]` | The brand's theme clips and each music style, as audio alone. |
| `sound <workspace> <video> --draft N --music NAME` | Mixes music, voices and effects onto copies of a draft's films, with a measurement report. |

The timeline format is in [references/motion-guide.md](references/motion-guide.md).

`scripts/produce.py` covers the steps around a render ([references/production-guide.md](references/production-guide.md)):

| Command | Does |
|---|---|
| `stills <workspace> <video>` | Settled stills from the real scene code, in `animatic/`. |
| `options <workspace> <character> --file f.json` | A labelled sheet of versions of one character. |
| `sheet <workspace> <character>` | Every mood and pose of one character. |
| `review <workspace> <video> --draft N [--sound M]` | Stills pulled from the film, checks and changes since the last draft. |
| `retime <workspace> <video> --scale F / --beat N=S` | New timings; the old timeline is kept. |
| `release <workspace> <video> --draft N (--sound M \| --silent) [--also D:S]` | Copies films to `final/` with a manifest and makes the recorded variants; refuses open issues. |
| `variant <workspace> <video> --release R --height 720` | Smaller copies of a release. |

## Prerequisites

- Python 3.9 or later on `PATH` as `python3`.
- Web access for reading a brand's site and for research.
- `ffmpeg` and `ffprobe` (5.1 or later), for reading existing videos and for rendering films. Without them a video is logged and reported as unread, and nothing is rendered.

- For storyboards and motion: Python 3.12 or later with `skia-python`, `numpy` and `scipy` (versions in `scripts/requirements.txt`), in `~/.schmimzab/venv` or wherever `SCHMIMZAB_ANIMATIONS_PYTHON` points. The command asks before installing. See [references/engine-guide.md](references/engine-guide.md).

## Labels

None. The plugin does not read or file GitHub Issues.

## Privacy

Brand, client and personal content lives in the workspace on your disk. Nothing from a workspace belongs in this repository.

## Tests

```bash
python3 -B plugins/schmimzab-animations/tests/check_workspace.py
```

```bash
python3 -B plugins/schmimzab-animations/tests/check_video_frames.py
```

```bash
~/.schmimzab/venv/bin/python -B plugins/schmimzab-animations/tests/check_engine.py
```

```bash
~/.schmimzab/venv/bin/python -B plugins/schmimzab-animations/tests/check_motion.py
```

```bash
~/.schmimzab/venv/bin/python -B plugins/schmimzab-animations/tests/check_produce.py
```

```bash
~/.schmimzab/venv/bin/python -B plugins/schmimzab-animations/tests/check_audio.py
```

```bash
~/.schmimzab/venv/bin/python -B plugins/schmimzab-animations/tests/check_analyse.py
```

The first needs only Python; the second ffmpeg; the third the drawing packages; the rest the drawing packages and ffmpeg (the timeline tests in the fourth run without either). Each skips what it cannot run.

## Limits

- Characters come from a fixed set of settings; there is no walking, and nothing larger than 1080p.
- Documents the available tools cannot read (some office formats) are reported as unread; supply them as PDF or text.
- The maker of these videos cannot hear audio or watch playback. Picture is checked from pulled frames and sound by measurement, and every delivery says so.
