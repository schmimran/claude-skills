# Workspace spec

A **workspace** is one folder holding everything the pipeline knows about one brand, plus every video made for it. It lives outside the plugin, wherever the owner keeps it. One brand per workspace: brands never share a folder.

`scripts/workspace.py` creates and reads this layout. Use it for scaffolding and state changes instead of creating folders by hand.

## Layout

```
<workspace>/
  config/
    workspace.json        marker: {schema, brand, created, tool}. Its presence is what makes a folder a workspace.
    README.md             preferences, standing instructions, a map of this folder
    brand.json            data the renderer reads (below)
    style-guide.md        the look and voice in words, provenance, what is unconfirmed
    learnings.md          dated lessons from past runs, newest first
    open-items.md         stand-in content and questions for the owner
    grounding/
      brand.md  company.md  people.md
      topics/<slug>.md    research for a specific topic, with sources
    assets/
      logos/  fonts/  audio/  reference/
    characters/<name>/    character.json (settings, including voice_pitch), versions/, notes.md, consent.json,
                          sheet-v<N>.png, voice-v<N>.m4a
    sources/              sources.json, the log of what the owner supplied (below); the files are not kept
  videos/
    <YYYY-MM-DD>-<slug>/
      state.json          phase status and one-off overrides (below)
      brief.md            the request, purpose, decisions and gaps for this video
      outline.md          structure, themes, beat table, open questions
      storyboard/  animatic/  source/  audio/  renders/  final/  variants/
```

From Phase 4, `source/` holds `scenes.py`, `timeline.json` and optionally `sound.json`, and each `renders/draft-v<N>/` holds the films, `segments/`, copies of the scenes and timeline, `report.json`, and any `music-options-v<M>/`, `sound-v<M>/` and `review-v<M>/` folders. `source/history/` keeps earlier timelines; `animatic/stills-v<N>/`, `audio/music-options-v<N>/`, `final/release-v<N>/` and `variants/set-v<N>/` hold the other outputs. Formats are in [motion-guide.md](motion-guide.md) and [production-guide.md](production-guide.md).

`assets/audio/` holds approved brand clips as `<id>.wav` with `clips.json` (id, role, seconds, hash, source, cut, rights, date added), written only by `workspace.py add-clip`; see the motion guide. `brand.json` `sound` holds the standing rules: `opening`, `closing`, `clips_over_music_db`, and `speaker` (the placeholder voice for a spoken line).

`brand.json` `transitions` holds the brand's transition look (see the motion guide); set it only from what the owner supplied or confirmed.

`brand.json` `observed` holds findings awaiting the owner (written by `workspace.py observe`); `confirm` moves each to the setting it names, to `learned` (`{value, policy, source, confirmed}`), to a video's overrides, or drops it. `learned` entries with `permanent` are followed without asking.

## The unfilled marker

Every scaffolded markdown file starts with the line `<!-- schmimzab:unfilled -->`. `workspace.py status` lists a file as **unfilled** while that line is present. Remove the line when the file holds real content. Do not remove it from a file that is still a blank template.

## `brand.json`

| Field | Meaning |
|---|---|
| `schema` | Layout version. Currently `1`. |
| `name` | Brand name as written in full. |
| `short_mark` | Initials or short form of the name, if the brand uses one, on a mark or in speech. |
| `lines` | The name as it is set on title cards, one entry per line (a one-line wordmark is one entry). |
| `tagline` | Recurring line, if the brand has one. |
| `url` | Web address as it should appear on screen. |
| `handles` | Social handles by platform, e.g. `{"instagram": "@example"}`. |
| `captions_case` | `upper`, `sentence` or `title`. |
| `palette` | Brand colours by name → hex. |
| `world_palette` | Colours made for the cartoon world (walls, floors, props) → hex. Never used as brand colours. |
| `fonts` | `display`, `body`, `label` → font family or file name in `assets/fonts/`. |
| `video_defaults` | One entry per recurring decision (below). |
| `characters` | Names of folders under `characters/`. Each holds a `character.json` ([engine-guide.md](engine-guide.md)). |
| `roles` | Which colour is used for what: role → palette name or hex. The roles are listed in [engine-guide.md](engine-guide.md). A named look carries its own. |
| `logo` | File name in `assets/logos/` that scenes draw. |
| `looks` | Named alternative looks that differ from the top-level one, e.g. `{"website": {"palette": {}, "fonts": {}, "provenance": ""}}`. The top-level palette and fonts are the default; a named look is used only when the owner asks. |
| `provenance` | Field or colour name → where the value came from and when. |
| `unconfirmed` | Field or colour names not yet checked with the owner. |

### `video_defaults` and decision policy

Each entry is `{"value": <any>, "policy": "permanent" | "ask-each-run", "default": <any, optional>}`.

- `permanent`: use `value` without asking.
- `ask-each-run`: ask on every interactive run; `default` (when present) is what a headless run uses.

The scaffold starts every entry as `{"value": null, "policy": "ask-each-run"}`. Entries: `orientation` (the main shape), `variants` (the usual extra versions, as `set-outputs` specs; always asked), `energy` (`low`, `mid` or `high`), `sound`, `music`, `opening_card`, `end_card`. Add entries as new recurring decisions appear. Length is not one: it follows from the content, so a `length_seconds` entry in an older workspace is not asked or applied unless the owner states a limit.

A **one-off** override is not written to `brand.json`. It goes in the video's `state.json` under `overrides`. An answer that contradicts nothing recorded (an `ask-each-run` decision, an accepted default) is not an override: it goes in `brief.md` under "Decided for this video".

## `state.json`

```json
{
  "schema": 1,
  "slug": "what-is-it",
  "title": "What is it?",
  "created": "2026-01-31",
  "updated": "2026-01-31",
  "phases": {
    "1-ground-truth": {"status": "pending"},
    "2-outline": {"status": "pending"},
    "3-sketch-storyboard": {"status": "pending"},
    "4-animation-storyboard": {"status": "pending"},
    "5-first-draft": {"status": "pending"},
    "6-polish": {"status": "pending"}
  },
  "main": {"format": "landscape", "look": null},
  "variants": [{"id": "portrait", "format": "portrait", "look": null, "height": null, "silent": false}],
  "overrides": []
}
```

Phase `status` is one of `pending`, `in-progress`, `awaiting-approval`, `approved`, `skipped`. Change it with `workspace.py set-phase`, not by hand.

An override entry is `{"field": "orientation", "value": "portrait", "scope": "one-off", "date": "2026-01-31", "reason": "asked for this video"}`.

## `sources/sources.json`

The log of everything the owner handed over. Written only by `workspace.py add-source` and `source-read`.

```json
{
  "schema": 1,
  "sources": [
    {"id": 1, "kind": "document", "mode": "reference", "origin": "/path/as/given/guide.pdf",
     "size": 48213, "sha256": "…", "added": "2026-01-31",
     "read": "2026-01-31", "note": "colours and voice taken"}
  ]
}
```

| Field | Meaning |
|---|---|
| `kind` | `website`, `document`, `image`, `video`, `audio`, `font`, `folder`, `other` (from the link or file extension) |
| `mode` | `reference` (a local file or folder, logged by path), `url` |
| `origin` | The resolved path, or the link as supplied. The original is never copied, moved or changed. |
| `read` | The date it was read, or `null` |
| `note` | What was taken from it, or why it could not be read |

## Naming

- Video folders: `<YYYY-MM-DD>-<slug>`, the date the video was started. The slug is lowercase letters, digits and single hyphens, and is unique within the workspace.
- Deliverables carry the version in the file name: `<slug>-v<N>-<format>.mp4`, e.g. `what-is-it-v3-landscape.mp4`. Earlier versions are kept.
- Topic files: `grounding/topics/<slug>.md`.

## `workspace.py`

| Command | Does | Writes |
|---|---|---|
| `status <dir>` | Reports `kind` (`missing`, `empty`, `workspace`, `prior-run`, `unknown`, `broken-workspace`), config files present / missing / unfilled, `brand.json` gaps, asset counts, sources (read or not, file still there or not), and each video's phases and next phase | nothing |
| `init <dir> --brand "<name>"` | Scaffolds `config/` and `videos/`. Refuses an existing workspace and any non-empty folder that is not one | new files only |
| `new-video <dir> <slug> [--title T] [--date D]` | Creates the video folder with `state.json`, `brief.md`, `outline.md` and the output folders. Refuses a duplicate slug | new files only |
| `set-phase <dir> <video> <phase> <status>` | Updates one phase in `state.json` | `state.json` |
| `inventory <dir> [--full]` | Lists what a folder holds, by kind, with a proposed destination for each; `--full` names every file | nothing |
| `add-source <dir> <path-or-url>` | Logs an artifact by path or link; copies nothing. A repeat is reported as a duplicate | `sources.json` |
| `source-read <dir> <id> "<note>"` | Marks a logged source as read | `sources.json` |
| `set-outputs <dir> <video> --main SHAPE[:look] [--variant SPEC]...` | Records what the video is delivered as | `state.json` |
| `add-clip <dir> <file> --id N --role R --rights T [--from S] [--to S]` | Copies or cuts an audio clip | `assets/audio/` |
| `save-character <dir> <name> --file F [--note T] [--real-person --consent T]` | Saves character settings, keeping the earlier version | `characters/<name>/` |
| `export-character <dir> <name> <folder>`, `import-character <dir> <folder>` | A character bundle out or in; never replaces | new files only |
| `observe <dir> <key> --value JSON --source T` | Holds a finding | `brand.json` |
| `confirm <dir> <key> --scope always\|ask\|video\|no [--video V] [--value JSON]` | Records the owner's answer | `brand.json` or `state.json` |

`scripts/video_frames.py` reads videos: `probe <file>` reports length, size, orientation, frame rate and whether there is sound; `frames <file> --out <empty dir> [--count N]` pulls evenly spaced stills and a contact sheet; `still <file> --at S --out <new .png> [--crop X,Y,W,H]` pulls one full-resolution still or a crop of it. It needs `ffmpeg` and `ffprobe`, and exits with code 3 when they are missing.

All output is JSON on stdout. A refusal exits with code 2 and prints `{"error": ...}` on stderr.
