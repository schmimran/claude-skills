# Artifact intake guide

How a brand's existing material becomes ground truth. Used when a new brand is scaffolded (Phase 0b) and whenever the owner hands over something new. General sourcing rules are in [ground-truth-guide.md](ground-truth-guide.md).

## The ask

A new brand needs one message: the brand's name and its short forms; what already shows the brand (links, files or a folder with a website, existing videos, documents, a brand guide, logos); and, only when the request names no video, what the first one is about. "None" is a complete answer. Do not follow up with a list of questions.

## Log every artifact first (orchestrator)

Before reading anything, log each item with `workspace.py add-source <workspace> <path-or-url>`.

- Each item is recorded in `config/sources/sources.json` with its path or link, size and checksum. **Nothing is copied.** The original is read where it is and never moved or changed.
- Once the facts and assets are extracted, the workspace must stand on its own: the owner may move or delete the originals. A source whose file is gone shows `exists: false` in `status`; ask for it again only if something still has to be read from it.
- Links are recorded as they were given.
- The same file or link twice is reported as a duplicate and not logged again.

When an artifact has been read, mark it with `workspace.py source-read <workspace> <id> "<what was taken from it>"`.

## What wins: earlier videos for branding

For everything about **branding** (colours, fonts, logo treatment, tagline, voice, captions, opening and ending, characters, look), the brand's earlier videos come first. A website, document or logo file fills only what the videos do not show.

- The videos' values go in `brand.json` `palette`, `world_palette`, `fonts` and the other top-level fields.
- A different set from another source is kept whole as a named look: `looks.<name>` (for example `looks.website`), with its own provenance. It is used only when the owner asks for it.
- A value from a video is still approximate. Winning does not make it confirmed. An exact value that plainly describes **the same colour or font** (a brand guide stating the hex of the colour seen) replaces the estimate.
- Facts that are not branding (web address, handles, services, process, people) come from the best source: exact text beats pixels.
- With no videos, the order is: brand guide or logo file, then website.
- Mention a difference once, in the summary. Do not ask the owner to choose.

## Exact, read from a frame, and approximate

This distinction decides what may be used without the owner's confirmation.

| | How the value was obtained | Examples | Recorded as |
|---|---|---|---|
| **Exact** | Read as text or measured | A hex colour in CSS or an SVG, a font name in a brand guide, a web address printed in a document, a video's resolution and length | The value, with its source |
| **Read from a frame** | Legible text in a video or image | A web address or line on an end card | Verbatim, with its source, **and listed in `unconfirmed`** until a text source or the owner confirms it |
| **Approximate** | Judged from pixels | A colour sampled from a logo image or a video frame, a font guessed from its shape, a character's look | The value, with its source, **and listed in `unconfirmed`** |

Never present an approximate value as exact. A colour taken from a compressed video frame is a starting point, not the brand's colour.

## Reading each kind

### Website

Launch `schmimzab-researcher` in `MODE: brand` with the link. With no video in progress, the gaps are the brand basics: name and display lines, web address, handles, colours, fonts, voice, and the process a customer goes through.

### Documents

Brand guides, decks, one-pagers, briefs, copy. Read the text and take:

- the name exactly as written, and how it is broken into lines;
- colours and fonts the document **states** (exact), and where it says each is used;
- taglines, sign-offs, catch phrases, and real example lines that show the voice;
- people, their roles, and anything said about how they should or should not be shown;
- the process or offer, as steps.

A document that cannot be read with the tools available is reported as unread, with a suggestion to supply it as PDF or text.

### Images and logos

- An SVG is text: read its fill and stroke colours as exact values.
- For a raster image, describe the mark (shape, wording, arrangement) and name its colours approximately.
- Record whether each logo file looks like an original or a screenshot. Screenshots are reference only.
- A picture of a person or character: record the few details that make the likeness. Do not identify a real person from their face; use the name the owner or the file supplies.

Logo files go to `config/assets/logos/`; character and look references to `config/assets/reference/`. The orchestrator does this; the reader only reports what to extract (file and time).

### Videos

Run `video_frames.py probe <file>` for the measured facts, then `video_frames.py frames <file> --out <an empty temporary folder, one per video>` and look at the contact sheet and the individual stills. Stills are 960 px wide by default (`--width` changes it, `--count` the number). Use `video_frames.py still <file> --at <seconds> --out <file.png>` for full resolution, and around 1 to 2 seconds in when the first still catches an opening mid-fade.

Measured (exact): orientation, resolution, length, frame rate, whether there is a sound track.

Seen in frames (approximate):

- **Opening:** what the first second shows (a branded card, a lead-in, straight into a scene).
- **Ending:** what the last frame shows: web address, handle, a line, a button.
- **Captions:** whether they exist, their case, position and bar style.
- **Characters:** who appears, and the details that distinguish each.
- **Look:** drawing style, outlines, background, palette and its temperature.
- **Pacing:** roughly how often the picture changes, judged from the spread of stills.

The reader cannot hear. What measurement shows about sound and movement comes from the analysis below; beyond that, report that a video has sound and nothing more about it. Which sounds are the brand's (theme, opening or closing chime), and who may use them, are questions for the owner; approved ones are added with `workspace.py add-clip`, cut from the video if the owner wants that.

If `video_frames.py` exits with code 3, ffmpeg is not installed: the video stays logged and is reported as unread.

### How a video sounds and moves

For each video chosen, run (with the drawing Python):

```bash
<PY> -B <PLUGIN ROOT>/scripts/analyse.py <video> --out <new temporary folder>
```

Read `analysis.json` and look at every half-second sheet. Without the packages or ffmpeg, say that sound and motion were not analysed.

| Take | From | Sure enough? |
|---|---|---|
| Tempo | `sound.tempo` | Only when its note says it agrees; half and double readings happen |
| Level arc, full stops, sharp jumps | `sound.level_every_2s`, `full_stops` | Times and levels are measured; what they are (music, effect, speech) is not known |
| Pace: time between picture and caption changes | `picture` | Estimates; captions are found only as dark bars near the bottom |
| Camera moves | `picture.camera`, confirmed on the sheets | Often missed |
| Transitions (shape, tilt, colour), how things arrive, gestures, walking, colour changes, opening and end cards | **your own reading of the sheets** | Say "read from frames" |

**Nothing found this way is the brand until the owner says so.** Hold each finding with `workspace.py observe <workspace> <key> --value <JSON> --source "<video, estimate or read from frames>"`. The engine reads `transitions.wipe|slide|iris|dissolve` (`angle`, `color`, `band`, `reverse`) and `sound.opening|closing|clips_over_music_db|speaker` by itself. `energy`, `orientation`, `variants`, `sound`, `music`, `opening_card` and `end_card` become video defaults, which you apply when writing the outline and recording outputs. Anything else takes a plain name such as `motion.arrivals` or `pacing.caption_seconds`, and is applied by following it when writing outlines and scenes.

**Confirm in one table**: finding, what was seen (with a still), your proposed answer, and for each the owner chooses **always**, **ask each video**, **this video only**, or **no**. Record with `workspace.py confirm <workspace> <key> --scope ...`; "this video only" before a video exists stays pending until it does. Headless: apply nothing; leave findings pending and report them.

**Name the gaps at the same time.** Say which confirmed things the engine cannot reproduce: check them against the lists in the engine and motion guides (poses, moods, transitions, camera moves, music styles; tempo follows energy at 96, 120 or 128, so another tempo needs the brand's own theme; no walking).

## A folder

Run `workspace.py inventory <folder> --full`, then choose. Read a representative set, not everything:

| In the folder | Read |
|---|---|
| Videos | The latest cut of each video, in each orientation it has: the file in `final/`, otherwise the highest version number. Skip earlier drafts and music-option renders. |
| Logos, brand books, tokens, documents | All of them |
| Reference pictures | Those a character or look is based on |
| Lessons documents | Distil what applies into `config/learnings.md`; never paste whole |
| A folder holding `character-bundle.json` | Import it with `workspace.py import-character`, as the character guide describes |
| Audio | Not heard. Note what is there and ask which are the brand's theme, chimes or sign-off sounds, and who may use them. Add each one the owner approves with `workspace.py add-clip` |
| Fonts, source code | Not read. Note what is there; copy a font into `config/assets/` only if the owner agrees |

Say which files were chosen and why a video's latest cut was judged so when there is no `final/` folder.

### What to extract

The sources are not kept, so take what later phases need while they are available:

- a still of each opening and ending, and one showing each recurring character clearly, into `config/assets/reference/` (`video_frames.py still`);
- the logo: the original file when one exists, otherwise a full-resolution crop from a video, into `config/assets/logos/`. A crop is reference only and listed in `unconfirmed`.

## What existing videos do and do not establish (orchestrator)

One existing video is evidence of what was done once, not a rule. Record what it shows as follows:

| Observed | Recorded in `brand.json` `video_defaults` as |
|---|---|
| Orientation | `policy: ask-each-run`, with the observed value as `default` |
| Opening card, end card | `policy: ask-each-run`, with a short description as `default` |
| Sound present | `sound`: `policy: ask-each-run`, `default: true` |

Never record an observed value as `permanent`. Only the owner makes a decision permanent.

When videos differ, the `default` is what most of them do, and a tie goes to the highest version of the most recent one. For orientation, where a video made in both counts for both, the default may be a list. Note the variation in `style-guide.md`.

## Where things go (orchestrator)

| Extracted | Goes to |
|---|---|
| Name, lines, URL, handles, colours, fonts | `brand.json`, each with a `provenance` entry naming the artifact; another source's differing set under `looks` |
| Approximate and read-from-a-frame values | the same place, plus `unconfirmed` |
| Voice, look, captions, opening and ending, in words | `style-guide.md`, with the provenance table |
| What the brand is and what the business does | `grounding/brand.md`, `grounding/company.md` |
| People | `grounding/people.md` |
| Established characters (including cartoon ones) | `style-guide.md` "Characters", and `brand.json` `characters` once a folder exists. `grounding/people.md` is for real people only and stays unfilled when none is known |
| Things only the owner can settle | `open-items.md` |

## The summary

End intake with a short summary, not a questionnaire:

1. what was established, and from which artifact;
2. what is approximate and waiting for confirmation;
3. what is still blank;
4. anything that could not be read, and why.

Blanks are filled later, when a video needs them.
