# Production guide: Phases 4 to 6

From an approved sketch to released films. The tools are `animate.py` (formats, movement, rendering and sound are in [motion-guide.md](motion-guide.md)) and `produce.py`, both run with the drawing environment's Python. Everything is versioned: no run overwrites an earlier output.

**Quality limit of this version.** Characters come from a fixed set of settings and the movement set is small (gestures, blinks, talking, things arriving, camera moves, transitions; no walking). Say so when presenting; do not promise art the engine cannot draw.

**Nobody making the video can watch or hear it.** Picture is judged from stills and sound from measurements. Say it every time.

## Phase 4: animation storyboard and music

Entry: the sketch is approved.

1. `animate.py init <workspace> <video> --sketch <approved version> --energy <the outline's: low, mid or high>` creates `source/`.
2. **Direct the movement** in `source/scenes.py` and `source/timeline.json`: who talks when, what arrives when, gestures, camera moves, transitions, and the outline's energy changes and pauses, per the motion guide. Keep captions word for word.
3. A look decision (a character, an outfit, a palette) is shown as labelled options first:
   - `produce.py options <workspace> <character> --file options.json`, where the file is a list like `[{"label": "A  glasses", "settings": {"glasses": true}}, ...]` (2 to 6). Write it in the video folder. When one is chosen, copy its settings into `character.json`.
   - Palettes and looks: `storyboard.py render ... --look <name>` for each.
4. `animate.py check`, then `produce.py stills <workspace> <video>`: settled stills drawn by the real scene code. Look at every sheet.
5. **Music**, unless `brand.json` fixes it: `animate.py music <workspace> <video>` writes the brand's theme clips and each style as audio. Place any other brand clips the outline calls for in `source/sound.json`.
6. Present the stills and the music options together. Gate: the owner approves the stills and names the music. Record the music in `source/sound.json`.

## Phase 5: first full draft and review rounds

Entry: stills approved.

Each round:

1. `animate.py render <workspace> <video>`, then `animate.py sound <workspace> <video> --draft N`.
2. `produce.py review <workspace> <video> --draft N --sound M`. Read `review.md` and look at its sheets.
3. Fix what the checks and your own look find; render again before showing the owner.
4. **Present**: the films, what changed since the last round and which note each change answers, rough spots, open items.
5. **Apply feedback** as named changes. Edit `source/`, then render a new draft. Picture-only changes confined to some beats may use `--only ... --from N`. Sound-only changes (`source/sound.json`) need only a new `sound` run.
6. A changed caption updates `outline.md` too.
7. Add what the owner corrected or preferred to `config/learnings.md`, dated. Ask about scope only when feedback contradicts a recorded brand value.

Gate: the owner is happy with a draft. Name the draft and sound version in `brief.md`. If the workspace is a git repository, offer to commit the video folder and config changes; commit only on a yes.

## Phase 6: polish and release candidate

Entry: a draft is approved.

- Timing: `produce.py retime <workspace> <video> --scale 1.1`, or `--beat 4=1.5` / `--beat 4=-1`. The old timeline is kept in `source/history/`. `--scale` speeds up or slows down the movement in `scenes.py` too; `--beat` only adds or removes time, so run `check` and look.
- "Faster" or "slower" is a `retime`. "More energy" or "calmer" is the timeline's `energy` (whole video or some beats) and needs a render. A vague request gets up to three options, starting with ones that differ only in sound (`source/sound.json`, then `sound` for each).
- Confirm the music, and that every stand-in in `config/open-items.md` for this video is replaced or accepted.

### Variants

The versions were chosen with the outline (`state.json` `main` and `variants`). Phases 4 and 5 work on the main version only: `animate.py render` draws it by default. Once the main draft is approved, which is here:

| Variant | How |
|---|---|
| Another shape, same look | `animate.py render <workspace> <video> --all` renders the main shape and these together; check each by eye (square uses the portrait positions unless a scene says otherwise), then `sound` |
| Another colour look | `animate.py render ... --formats <shape> --look <name>`, a draft of its own, then `sound` |
| Smaller size, silent | Nothing to render: `release` makes them from the drafts |

`produce.py release <workspace> <video> --draft N --sound M --also D:S` includes further drafts. It refuses while a recorded variant is not covered. Show the variants together for approval. A change made after this applies to every version: render them all again.

A variant asked for after a release: record it with `set-outputs`, render what it needs, and make a new release. `produce.py variant <workspace> <video> --release R --height 720` makes extra smaller copies of an existing release. Larger than 1080p is not available.

- Release: after the last change, render, sound and review every draft the release needs. Then `produce.py release <workspace> <video> --draft N --sound M [--also D:S]...` copies the films into `final/release-vR/` with a manifest. It refuses when issues are open, a recorded variant is not covered, or `source/` has changed since a draft. Use `--accept-issues` only after the owner has seen the list and said yes; use `--silent` only when the owner wants no sound.

Gate: the owner approves the release candidate. A release is files on disk; the plugin publishes nothing.

## Headless

A headless run never approves anything and never releases. It may:

- Phase 4, only when the sketch is approved: make stills and music options, and leave the phase `awaiting-approval`.
- Phase 5, only when Phase 4 is approved: render, add the music recorded in `source/sound.json`, review, and leave it `awaiting-approval`.
- Phase 6: only apply a change the request states exactly (a number of seconds, a named music style), then render and review; and make smaller-size copies of an approved release when the request names the sizes.

Anything else stops with the report in the protocol, saying what is waiting for a person.
