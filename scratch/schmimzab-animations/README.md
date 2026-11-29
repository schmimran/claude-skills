# scratch/schmimzab-animations

Temporary build scratch for the `schmimzab-animations` plugin. It is **not** part of the plugin and is deleted when the plugin is finished (along with the `scratch/*/handoff/` line in the root `.gitignore`).

| Path | In git | What it is |
|---|---|---|
| `ROADMAP.md` | yes | The multi-slice build plan and checklist. Read it first; update it in the same commit as the work it records. |
| `README.md` | yes | This file. |
| `handoff/` | **no** (ignored) | A subset of the prior claude.ai session's material that the build needs. It names clients and people, and this repo is public, so it must never be committed. |

## What is in `handoff/`

It exists only in the working clone where it was copied. A git worktree, a fresh clone or a cloud session has `ROADMAP.md` but not `handoff/`.

| Path | Contents |
|---|---|
| `ORIGINAL-README.md` | The handoff package's own file-by-file index (covers files that were not copied too). |
| `docs/` | The lessons-learned handoff, the playbook, and a research brief with outline. |
| `brands/` | Two brand books with tokens and logo screenshots, and one character reference picture. |
| `source/bvb-video/` | The shared engine (`eng.py`, `movie.py`), the first film's scenes and sound, sheet helpers, and the only copy of `fonts/`. |
| `source/wiv-video/`, `source/fss-video/` | The second and third films. Their `fonts` entries are symlinks to `../bvb-video/fonts`. |
| `examples/` | Character option sheets, storyboards, key-frame and check sheets, music options. |
| `videos/` | Four finished videos for probing and pulling frames. |

Left out of the copy: `_v*` backup files, one-off patch scripts, the first storyboard generator, canvas and design-system HTML, the working stills, duplicate font folders, and eight of the twelve videos.

## Rules

- Nothing from `handoff/` goes into `plugins/` or into git. Lessons are rewritten brand-neutral before they enter the plugin.
- Brand data (names, people, palettes, characters) belongs in a brand workspace, never in the plugin.
