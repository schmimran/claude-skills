# schmimzab-animations

A Claude Code plugin that makes **animated 2D explainer videos** for websites and social media: cut-out cartoon style, captions that carry the story, wordless beep dialogue, original music.

**Status: in development (0.2.0).** The pipeline runs from an empty folder to an approved outline. Storyboards, animation, sound, polish and variants are not built yet; the command says so and stops when it reaches them.

---

## What It Does

One `/schmimzab-animations` command acts as the producer for one brand. It keeps that brand's **workspace** (a folder on your disk, outside this plugin) accurate, and moves one video at a time through the phases.

| Phase | Name | Status | What happens |
|-------|------|--------|-------------|
| 0 | Assess inputs | built | Reads the workspace: what the config holds, what is blank, which videos exist and where each stands. Recognises a folder of prior-run material and proposes where each piece would go. |
| 0b | Scaffold a brand | built | For a missing or empty folder: asks for the brand name, nothing else, and creates the workspace. |
| 1 | Ground truth | built | Lists the gaps *this video* needs, reads the brand's own site (exact colours and fonts from the live CSS, wording, process), researches the topic with citations, and records everything with its source. |
| 2 | Outline | built | Writes themes, a structure, and a beat table (time, beat, caption, what we see). Open questions sit inside the outline, each with a proposed default. |
| 3 | Sketch storyboard | planned | A cheap sketch for approval. |
| 4 | Animation storyboard | planned | Refined stills, plus music options as audio. |
| 5 | First full draft | planned | Animation with sound matched to each section; review rounds. |
| 6 | Polish | planned | Timing and look edits, music check, release candidate. |
| 7 | Variants | planned | Orientations, resolutions and colours per platform. |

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

It asks for the brand name, scaffolds the workspace, then starts on ground truth.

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
| `--phase <0\|1\|2>` | Enter at this phase. Phase 0 always runs first. |
| `--headless` | Nobody is available to answer: use recorded defaults, stop cleanly at anything that needs a person. |
| anything else | What the video is about. |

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
  videos/<YYYY-MM-DD>-<slug>/
    state.json  brief.md  outline.md
    storyboard/ animatic/ source/ audio/ renders/ final/ variants/
```

The config fills in as videos need it. Nothing is asked up front beyond the brand name. The full field reference is in [references/workspace-spec.md](references/workspace-spec.md).

### Decisions and their scope

Recurring decisions (orientation, length, sound, music, opening card, end card) are stored in `brand.json` with a policy:

- **permanent**: used without asking.
- **ask each run**: asked every time, with an optional default for headless runs.
- **one-off**: recorded on the video only, not in the brand config.

When a run contradicts the config, the command does what was asked and then asks once which of the three it is.

---

## Agents

| Agent | Phase | Role |
|---|---|---|
| `schmimzab-researcher` | 1 | `MODE: brand` reads the brand's own site. `MODE: topic` writes a cited brief with claims to soften and flags for the owner. It writes only grounding files; the orchestrator checks its report before recording anything in the config. |

## Scripts

`scripts/workspace.py` (Python standard library only) does the scaffolding and state changes so they are the same every time:

| Command | Does |
|---|---|
| `status <dir>` | Reports what a folder is and what its config and videos hold. Writes nothing. |
| `init <dir> --brand "<name>"` | Scaffolds a workspace. Refuses an existing workspace or any other non-empty folder. |
| `new-video <dir> <slug>` | Creates a video folder with its state, brief and outline. |
| `set-phase <dir> <video> <phase> <status>` | Updates one phase's status. |
| `inventory <dir>` | Lists prior-run material by kind with a proposed destination. Writes nothing. |

---

## Prerequisites

- Python 3.9 or later on `PATH` as `python3`.
- Web access for Phase 1 research.

No packages to install in this version. The animation phases will add a Python environment (Skia, numpy, scipy) and ffmpeg.

## Labels

None. The plugin does not read or file GitHub Issues.

## Privacy

Brand, client and personal content lives in the workspace on your disk. Nothing from a workspace belongs in this repository.

## Tests

```bash
python3 -B plugins/schmimzab-animations/tests/check_workspace.py
```

## Limits

- The pipeline stops after the outline in 0.2.0.
- The maker of these videos cannot hear audio or watch playback. When the animation phases exist, picture will be checked from pulled frames and sound by measurement, and every delivery will say so.
