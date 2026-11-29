# schmimzab-animations: build roadmap

The working plan for building the plugin across sessions. **Start here.** Tick boxes as work lands, add to the decisions log, and commit this file with the work it records. Nothing in this file is settled forever: slices can be split or re-ordered.

## Start here (new session)

**State at 2026-11-28:** 0.9.1 (all phases) is merged into `integration` (PR 69), not yet into `stage`. The owner ran it end to end in a fresh session, took notes, and settled each one; the plan is under "Second round" below. All nine slices and character bundles are built (0.18.3) on `feature/schmimzab-analysis`, passed `/simplify`, code review and security review (2026-11-29), with one pull request into `integration`. Next: the owner's execution test. The owner's brand workspaces live outside the repo. Drawing environment: `~/.schmimzab/venv`.

1. Read this file, then `plugins/schmimzab-animations/README.md` and the repo `CLAUDE.md`.
2. Branch from `integration` and PR back into it; `integration` is promoted to `stage` by its own PR. Follow the global rules: plan first, version bump on every plugin edit, one logical change per commit.
3. `scratch/schmimzab-animations/handoff/` holds the prior-run material if this clone has it (see `README.md` beside this file). If it is missing, the engine port cannot proceed from this clone.
4. Sandbox for trying the plugin: an empty brand workspace folder outside the repo (the owner attaches it to the session).
5. Find the first unticked box under "Slices" and plan from there.

## What the tool is

A marketing tool that makes animated 2D explainer videos (cut-out cartoon style) for websites and social media. One brand per workspace. It must be able to jump to a single phase, and an established brand must be able to run it headless with few inputs.

## Durable design

### Workspace (one per brand, outside this repo)

```
<workspace>/
  config/
    workspace.json     marker: schema version, brand name, dates
    README.md          preferences and working notes
    brand.json         names, lines, URL, handles, palette, fonts, defaults, decision policies
    style-guide.md     colour, type, voice, video look, music guidance; provenance; unconfirmed
    learnings.md       dated lessons from past runs
    open-items.md      stand-ins and questions for the owner
    grounding/         brand.md, company.md, people.md, topics/<slug>.md, with sources
    assets/            logos/ fonts/ audio/ reference/
    characters/<name>/ character sheet, reference stills, rig code
  videos/<YYYY-MM-DD>-<slug>/
    state.json         phase status
    brief.md outline.md storyboard/ animatic/ source/ audio/ renders/ final/ variants/
```

### Phases

| # | Phase | Output | Gate |
|---|---|---|---|
| 0 | Assess inputs | Status report | none |
| 0b | Set up a brand from existing artifacts | `config/` tree, filled from site, videos, documents | brand name given |
| 1 | Ground truth and research | `grounding/`, `style-guide.md`, `open-items.md` | gaps for this video closed or listed |
| 2 | Outline, questions embedded | `outline.md` | owner approves the outline |
| 3 | Sketch storyboard | `storyboard/` | owner approves the sketch |
| 4 | Animation storyboard + music options | `animatic/`, audio options | owner approves stills and picks music |
| 5 | First full draft, iterate, commit | `renders/`, `source/`, `audio/` | owner is happy with a draft |
| 6 | Polish and release candidate | `final/` | owner approves, music confirmed |
| 7 | Variants | `variants/` | owner says which are needed |

### Rules that hold across phases

- **Override scope.** When a run contradicts the config, record the answer as `permanent`, `one-off` or `ask-each-run`.
- **Headless.** Uses `permanent` values and defaults; stops cleanly on anything that needs an answer.
- **Few questions.** Ask only what the task at hand needs. Phase 2 questions live inside the outline.
- **Stills before motion.** Every look decision is shown as labelled options before anything is animated.
- **Captions carry the story.** Sound is a layer on top. Dialogue is wordless beeps with clear captions.
- **Reading time.** Important points linger; nothing unimportant holds the viewer up.
- **Limits of checking.** The maker cannot hear audio or watch playback. Picture is checked from pulled frames, sound by measurement, and every delivery says so.
- **Public repo.** No brand, client or personal content in `plugins/` or in git.

### Engine (to be ported)

Python + Skia drawing, numpy/scipy sound synthesis, ffmpeg for encode, concat and mux. From the prior run: one layout object carries every format, each scene renders to its own file, sound-only changes never re-render picture. To fix in the port: brands as data (`brand.json`) instead of a hard-coded table; characters out of the engine and into the workspace; one timeline file read by picture, dialogue, effects and music.

## Current direction (owner, 2026-11-28)

The goal is the plugin, not the test video; iteration on the Intune video has stopped. Reach a beta or MVP first: the plugin only has to be able to iterate to where a video needs to go. Then come back for targeted quality rounds, followed by a clean video build from scratch.

- The owner is collecting notes for the second round. Known so far: unhappy with the quality of the characters and visuals. Details are deliberately left open; do not guess at them or start on them.

## Second round (owner, 2026-11-28)

Decisions from the owner's notes on the end-to-end run. They replace the "intake and characters from photos" proposals further down where they differ.

1. Never ask length. Ask energy; the outline proposes where it rises, falls and pauses (picture holds, music drops or stops). Speed changes are polish.
2. A separate character command, also reached from the main one: photos, a picture or a description; 3-4 options; saves character, sheet, notes, voice and consent, keeping old versions. Likeness: more drawing parts.
3. Brand audio (theme, chimes, stings, effects) at intake, drafts or polish; approved clips copied or cut into the workspace with source and rights recorded; no downloaded music.
4. Source analysis learns sound, motion and pacing as estimates; the owner confirms each as always, ask each video, or this video only; engine gaps are reported at intake.
5. Variants are asked at intake, with defaults from config, not a phase; main version first; built before polish ends; one release. Shorter cuts are out of this round.
6. Transitions adjustable per brand (angle, direction, colour, edge).
7. Movement first: camera moves, expressions and head, richer gestures. Walking later.
8. Characters keep wordless babble, distinct and emotional, automatic. A spoken line is optional, for punctuation only, one speaker per brand; the built-in Mac voice is a draft placeholder and release is blocked while it remains.
9. Level jumps are a brand rule: balance automatically, keep deliberate drops, report, save adjustments.

Assumed unless the owner corrects: the video's energy wins over a brand's usual pace; no per-video choice between spoken words and key points in captions; analysis is confirmed from one table and headless applies only confirmed values; photos and likenesses never enter this repo.

| Slice | Version | Content |
|---|---|---|
| [x] 1 | 0.10.0 | Energy, pauses, speed |
| [x] 2 | 0.11.0 | Brand audio and levels (cut times are owner-given; bar-line finding not built) |
| [x] 3 | 0.12.0 | Variants at intake |
| [x] 4 | 0.13.0 | Transitions, camera and colour drain |
| [x] 5 | 0.14.0 | Babble moods and spoken line (whether mood is audible is unjudged: owner to listen) |
| [x] 7 | 0.15.0 | Likeness parts, faces, head and gestures (built first; likeness unjudged by the owner) |
| [x] 6 | 0.16.0 | Character command (never run as a command yet) |
| [x] 8-9 | 0.17.0 | Sound, motion and pacing analysis with owner confirmation (key and named sections not built) |

- Deferred by the owner until after general availability (2026-11-29): character likeness. 0.18.0 added bundle export and import and a bow tie; one bundle was drawn as a test and not approved. Known limits: generic face, short-crop hair and stubble missing, dark arms vanish on dark tops, think and facepalm poses, head turn barely shows; a second character was not drawn.
- 0.10.1: after the first samples dragged, energy also drives tempo (96/120/128), level and babble; a throwaway prototype of the owner's reference pacing was judged "definitely better". The proof is an execution test after the build.
- 0.10.0: existing timelines render bit-identically; scene files move with energy only where they leave `seconds` off and space arrivals by `s.gap`.

## Slices

### Step 0: scratch and roadmap
- [x] `scratch/schmimzab-animations/` with `ROADMAP.md`, `README.md`, ignored `handoff/`
- [x] `.gitignore` rule `scratch/*/handoff/`

### Slice 1 (0.2.0): Phases 0, 0b, 1, 2. No new dependencies.
- [x] `scripts/workspace.py`: `status`, `init`, `new-video`, `set-phase`, `inventory`
- [x] `references/templates/` for the scaffold (ten files)
- [x] `tests/check_workspace.py` (passes)
- [x] `references/`: `workspace-spec.md`, `pipeline-protocol.md`, `ground-truth-guide.md`, `outline-guide.md`, `lessons-learned.md`
- [x] `commands/schmimzab-animations.md`: root resolution, arguments, Phases 0–2, clean stop for 3–7
- [x] `agents/schmimzab-researcher.md`: `MODE: brand` and `MODE: topic`
- [x] Version 0.2.0 in `plugin.json`, `marketplace.json`, root README; plugin README; `CLAUDE.md` tree and test command
- [x] Live run of Phases 0–2 with the owner against the sandbox workspace (2026-11-28; orchestrated by hand, see slice 1c)
- [x] 0.5.2 merged into `stage` by PR 66 (`/simplify` skipped; review and security check in one lighter pass)

### Slice 1b (0.3.0): Phase 0b learns from existing artifacts
- [x] 0b asks once for the brand name and for links or files that show the brand
- [x] `workspace.py add-source` / `source-read`, `config/sources/` and its log
- [x] `scripts/video_frames.py` (`probe`, `frames` + contact sheet) and `tests/check_video_frames.py`
- [x] `agents/schmimzab-artifact-reader.md`, `references/artifact-intake-guide.md`
- [x] Exact versus approximate rule; observed video traits become `ask-each-run` defaults
- [x] Live test: new brand from a folder of videos, then its website (2026-11-28). Documents and supplied logo files not exercised

### Slice 1c (0.4.0): fixes from the live test
- [x] Sources read in place, never copied; a folder is read as latest cuts plus logos and documents; `inventory --full`; `video_frames.py still` with crop
- [x] Earlier videos lead on branding; other sources kept as named `looks`; read-from-a-frame level; logo download needs a yes
- [x] Brand research before topic research; agent page, finding and report limits; merge into filled grounding files
- [x] One stop fewer: topic asked with the brand; Phase 1 flags join the outline
- [x] Rerun intake on a fresh folder from the same source files and compare with the first workspace (2026-11-28)
- [x] From the rerun (0.8.2): `still` named in the artifact reader's steps; word limit loosened; "read from a frame" in its colour table (not re-run live)
- [ ] No upgrade path for a 0.3.0 workspace (migrated by hand)
- [ ] `--plugin-dir` run: agent frontmatter (tools, model) and `${CLAUDE_PLUGIN_ROOT}` expansion are still unexercised. Tried 2026-11-28: the command and both agents registered, then the nested CLI stopped at "Invalid API key"
- [ ] Not built: colour sampling from stills; automatic extra opening stills
- [ ] Not exercised: documents, logo files, headless, the Phase 3 stop

### Slice 2 (0.5.0): stills engine and sketch storyboard
- [x] Owner approved `skia-python`, `numpy`, `scipy` in `~/.schmimzab/venv` (`SCHMIMZAB_ANIMATIONS_PYTHON`), Python 3.12.14 via `uv`; versions pinned in `scripts/requirements.txt`
- [x] `scripts/engine/`: draw, layout, brand (roles, named looks, fonts, logo), text and captions, stage checks, one adjustable character
- [x] `scripts/storyboard.py`, `tests/check_engine.py`, engine and storyboard guides, Phase 3 in the command
- [x] Intune sketch storyboard reviewed and approved by the owner (v2, 2026-11-28)
- [ ] Phase 3 has only been run by hand; an installed-plugin run is still unexercised

### Slice 2b (provisional): motion
- [x] 0.6.0: `source/timeline.json`, cut/dissolve/slide, caption fades, per-scene render and concat, `--only`/`--from` reuse, `animate.py`, `tests/check_motion.py`; silent Intune motion test rendered (about 17 s for 78 s in two formats, 4 workers)
- [x] 0.7.0: `engine/speech.py` (one syllable and blink schedule), `speech` in the timeline, breathing, talking, `appear`/`gesture`/`move`, wipe and iris; animated Intune draft v3
- [ ] Not built in motion: walking, mood changes mid-scene, camera push-in or shake, characters turning
- [ ] Owner to watch a draft: movement has been checked from still frames only
- [x] One timeline source for picture (`engine/timeline.py` is stdlib-only so sound can read it)
- [x] Sound reads the same timeline
- [x] 0.8.0: `engine/sound.py`, three music styles as options, beep voices, effects, per-beat energy, ducking, mix, measurement report; written fresh, not copied from the prior run
- [x] 0.8.1: five findings from a single-pass self-review fixed (speech rounding; reused segments keep warnings and cues; bad music setting; workspace spec)
- [ ] Owner to listen: sound has been judged only by measurement and a spectrogram
- [ ] Not built in sound: voice moods, effects beyond transitions and arrivals, musical stops cut to actions
- [x] Fixture film with sound (inside `check_motion.py`)

### Slice 3: Phase 4 (0.9.0)
- [x] Option sheets for characters (`produce.py options`); palettes and looks through `storyboard.py --look`
- [x] Animation storyboard stills from real scene code (`produce.py stills`)
- [x] Music options as audio before any draft
- [ ] Agents (storyboarder, animator): not built; the command does the work

### Slice 4: Phase 5 (0.9.0)
- [x] Scene code per video in `videos/<video>/source/`; speech schedule drives mouths and voices; music follows per-beat energy
- [x] Checks: caption dwell, reading rate, text fit, frame edges, audio levels; review pack (`produce.py review`)
- [x] Review rounds, learnings and commit-on-yes described in `production-guide.md` (not run through the command)

### Slice 5: Phases 6-7 and headless (0.9.0)
- [x] Retime with history; sound-only options; release with manifest; smaller-size variants; formats and looks through a new draft
- [x] Headless limits and clean-stop report (described; not run)
- [ ] Not built: sizes above 1080p, three sound options as one command

### Left before an MVP can be called tested
- [x] One end-to-end run of the command with `--plugin-dir`, from a fresh workspace (owner, 2026-11-28): reasonably good up to polish; the problems are the second-round notes
- [x] Owner's verdict on movement: the engine needs camera moves, expressions and richer gestures (second round)
- [x] `/simplify`, code review (ten findings, all fixed in 0.9.1) and security review (no findings) before the pull request, 2026-11-28
- [ ] Optional hardening noted by the security review, below its reporting bar: quote or file-pass URLs and summaries the agents put in shell commands; run the command's setup snippet with `python3 -I` (done in 0.16.0)

### After the current build: video intake and characters from photos
Deferred by the owner (2026-11-28) until the slices above are finished. Proposals only; plan with the owner first.
- [ ] Ask once per video, before research and outline: style; what drives it (host, story, quick information); for a host or story, who appears (existing character, real people from photos, invented options). Brands can save answers as permanent or ask-each-run; headless uses saved defaults or stops
- [ ] Characters from photos: the command runs the loop, an agent does each round (read photos, draw 3–4 labelled options, redraw from the owner's notes until approved)
- [ ] Save to `config/characters/<name>/`: settings, approved character sheet, notes, consent. Photos are read in place; photos and likenesses never enter git. A saved character can be revised, keeping the old version
- [ ] Undecided, likeness level: current settings only; more drawing parts (face shapes, builds, hair, glasses; recommended); or custom drawing code per person
- [ ] To confirm: "style" means the visual look. The engine draws only the cut-out cartoon style

## Decisions log

| Date | Decision | Why |
|---|---|---|
| 2026-11-28 | Port the Python + Skia engine from the prior run | Proven on three films; alternatives would mean re-proving the look |
| 2026-11-28 | Local sessions only; no claude.ai fetch-by-tag mechanism | The workspace is a folder on disk; avoids a release-tag step per version |
| 2026-11-28 | Slices are provisional after slice 1 | The owner does not want to be locked into a split |
| 2026-11-28 | One command, phase-addressable, rather than one command per phase | "Zero in on a task" without a menu of commands; revisit if it grows unwieldy |
| 2026-11-28 | One workspace per brand | Brands need to stay separate; config and grounding are per brand |
| 2026-11-28 | Prior-run material lives in ignored `scratch/*/handoff/` | Public repo; the material names clients and people |
| 2026-11-28 | `inventory <dir>` instead of the planned `import-handoff`; it only lists and proposes | Copying is a judgement per brand and needs the owner's yes, so the command does it, not the script |
| 2026-11-28 | Added `set-phase` and the `<!-- schmimzab:unfilled -->` marker | State changes and "is this file still a blank template" should be mechanical, not judged |
| 2026-11-28 | The researcher writes grounding files only; the orchestrator writes `brand.json` and `style-guide.md` | One writer for the data the renderer will read, and the report is checked before it is recorded |
| 2026-11-28 | Phase 0b extracts from existing artifacts (site, videos, documents, logos) | Owner's request: a new brand rarely starts from nothing |
| 2026-11-28 | Values seen in pixels are approximate and stay unconfirmed; an existing video sets defaults, never permanent values | A compressed frame is not the brand colour, and one old video is not policy |
| 2026-11-28 | A separate `schmimzab-artifact-reader` with no web tools, rather than a third researcher mode | Local artifacts need ffmpeg and file access, not the network; keeps each agent's Bash rule narrow |
| 2026-11-28 | ffmpeg is optional in this slice | Only video artifacts need it; without it they are logged and reported unread |
| 2026-11-28 | Sources are not kept; the workspace holds extracted facts and assets only | Owner: copies waste space. Replaces the copy-into-`config/sources/` design |
| 2026-11-28 | Earlier videos beat the website on all branding; other looks are stored by name | Owner's preference |
| 2026-11-28 | Phase 1 and 2 share one approval when nothing blocks | The live run asked the same questions twice |
| 2026-11-28 | Stills first: engine and Phase 3 before motion and sound | The owner sees the look on a real outline soonest |
| 2026-11-28 | The engine is rewritten, not copied; scenes are Python files in the video folder | Old code mixed one brand into the engine; scene functions are reused for animation |
| 2026-11-28 | One adjustable character ships; a brand's characters are settings in its workspace. No fonts ship | Public repo; answers two open questions |
| 2026-11-28 | Build the full roadmap with light testing before quality rounds | Owner's choice; reach a beta, then targeted improvements |
| 2026-11-28 | Motion split: pipeline first, then character motion, then sound | Owner took the recommendation |
| 2026-11-28 | Scenes play end to end and a transition sits in the new scene's first moments | The film's length and beat times stay the outline's; no overlap arithmetic for sound to mirror |
| 2026-11-28 | The motion output is a "motion test", not Phase 4 or 5, and sets no phase status | Looks are still approved as stills before the real draft |
| 2026-11-28 | Branch from and PR into `integration`; promote to `stage` in bulk by PR (replaces PRs straight into `stage`) | Owner's rule; settles the open question about the `integration` branch |

## Open questions

- Sibling brands that share one film (same scenes, different brand data): one workspace with brand variants, or two workspaces that share a video? Deferred to slice 2.
- Where delivered work is presented for review (local files only, or a published review page)?
- Whether spoken narration is ever in scope. The prior run used wordless beeps only.

## Learnings while building

(Add dated notes here: things that surprised you, dead ends, and anything a later session would otherwise rediscover.)

- 2026-11-28 (engine): the live-test brand's films were not made with the prior-run engine, so its characters and sets could not be ported; they are rebuilt from reference stills.
- 2026-11-28 (engine): current numpy and scipy need Python 3.12; the system Python is 3.9.6.
- 2026-11-28 (first sketch): looking at the sheets found two faults the checks missed, long hair reading as a beard and a panel over faces; the second is now checked (0.5.1). Layout overlaps between props, and a label near a head, still need eyes.
- 2026-11-28 (first sketch): about 380 lines of scene code for 12 beats in two formats. Shared scene helpers (room, split phone) may belong in the engine if a second video repeats them.
- 2026-11-28 (live test): handing over a whole folder of videos is the natural first move; 0.3.0 sent it down the prior-run route and read nothing.
- 2026-11-28 (live test): a brand's site and its videos can disagree completely (palette, fonts, tagline).
- 2026-11-28 (live test): three agents used about 500k tokens (reader 150k, brand 160k with 94 pages, topic 190k with 26 findings). Check whether the new limits hold.
- 2026-11-28 (live test): researchers run in parallel did not see each other's findings.
- 2026-11-28 (rerun, 0.4.0): the folder intake, no-copy sources, and logo and still extraction worked as written. The fresh workspace is 3.8 MB against 51 MB before. The reader's limit shortened the report to about 750 words but not its cost (about 179k tokens, 154k before).
- 2026-11-28 (rerun): the second read found partner logos and speaker-labelled captions that the first missed: the reader chose extra stills this time, so one pass does not establish everything.
- 2026-11-28: the owner keeps a continuing workspace and numbered fresh ones for comparing intake changes; both live outside the repo.
- 2026-11-28 (live test): agents were stood in by general-purpose subagents told to read the agent file.
- 2026-11-28: The prior engine's `eng.py`, `movie.py`, `scenes_a.py` and `scenes_b.py` are byte-identical across the three film folders, so `bvb-video/` is the one to port from. `music2.py` differs per film (section bounds).
- 2026-11-28: The prior `audio.py` keeps its own copy of scene lengths and transition durations (`LEN`, `TRD`) that mirror the film's scene list by hand. This is the "every timeline must change together" trap; the port needs one source.
- 2026-11-28: The system `python3` here is 3.9.6 with Pillow but without `skia` or `numpy`; ffmpeg and ffprobe are at `/opt/homebrew/bin`.
- 2026-11-28: `video_frames.py frames` with 12 stills on a 78-second portrait film gives a sheet where the opening card, end card and caption style are all legible. It is also the tool to reuse for pulling check frames from renders in later slices.
- 2026-11-28: `claude plugin validate` advises adding a `/plugin install <name> --marketplace <owner>/<repo>` line to the plugin README. No other plugin in this repo has one; left as is.
- 2026-11-28: `${CLAUDE_PLUGIN_ROOT}` may not expand in command bodies, so the command resolves `SZA_ROOT` itself (env override `SCHMIMZAB_ANIMATIONS_ROOT`, then the variable, then `installed_plugins.json`). For local testing before install, set `SCHMIMZAB_ANIMATIONS_ROOT` to the plugin folder or run `claude --plugin-dir`.
