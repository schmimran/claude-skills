# Ground truth guide

How Phase 1 establishes what is true about a brand and a topic. The goal is narrow: close the gaps **this video** needs. Do not research the whole business because a folder is empty.

## Order of sources

1. **What is already in the workspace.** Read `config/` first. Do not re-research what is recorded with a source and confirmed. A value listed in `unconfirmed` that a text source could settle is still a gap.
2. **The business's own site and materials.** Process steps, wording and tone come from here. Artifacts the owner supplies (existing videos, documents, logos) are read as [artifact-intake-guide.md](artifact-intake-guide.md) describes; values seen in pixels are approximate and stay unconfirmed.
3. **The owner**, for what no source can settle: who appears, what goes on the end card, what must not be said.
4. **Outside sources**, for explainer topics only.

## Branding: earlier videos first

Where the brand's earlier videos show a look, it stays the default and the site's differing colours, fonts and lines are recorded as a named look. See "What wins" in [artifact-intake-guide.md](artifact-intake-guide.md). The site still settles facts such as the address, services and process.

## Reading a brand's site

- Take the site's colours and fonts from its **live CSS**, not from screenshots. Fetch the page, find its stylesheets, and read the declared colours, font families and weights.
- Record the brand's own wording for what it does and how its process runs, as the customer experiences it. Quote real lines; they set the voice.
- Note the web address and social handles exactly as the site shows them.
- Note what the site does **not** show (prices, turnaround, a process step) so the video does not invent it unmarked.

## Provenance

Every value recorded gets a source and a date: "site CSS, 2026-01-31", "owner, in conversation", "made for the video". Put it in `provenance` in `brand.json` and in the table at the end of `style-guide.md`. A value with no source is listed under `unconfirmed`.

Distinguish three kinds of value and never blur them:

| Kind | Example | Rule |
|---|---|---|
| The brand's own | a button colour read from the site | Use exactly |
| Made for the video | a wall colour for the cartoon world | Keep in `world_palette`; never present as a brand colour |
| Stand-in | a price or an email wording that was guessed | List in `open-items.md`; replace before publishing |

## Logos and marks

Look in the owner's material first: a supplied logo file, otherwise a crop from a video. A logo supplied as a screenshot or cropped from a video is reference only; record which kind each file is, list an original under open items, and never redraw a mark by hand for finished work. If the material holds no usable logo and the brand's site serves one, ask before downloading it (headless: do not). After a yes, fetch it into a temporary folder, copy it into `config/assets/logos/` and record the address as its source.

## People

- Record who appears in or signs off on videos, and what they have asked for.
- Never put words in a real person's mouth without their sign-off. A quote attributed to a named person is a stand-in until they approve it.
- A character based on a real person is recorded with the few details that make the likeness, and whether photos or a finished drawing were the reference.

## Researching an explainer topic

Ask for a cited brief and a first outline in one pass. The brief contains:

1. **Findings**, each with a source. Prefer equipment makers, established practitioners, standards bodies and regulators. Mark marketing claims as claims.
2. **Claims to soften.** Where sources disagree or a claim is absolute ("removes no material", "never fails"), give the wording the sources support. This list is the most useful part of the brief.
3. **Numbers left out.** Any figure that cannot be sourced is dropped; use "rare" or "specialist" instead of an invented percentage.
4. **Flags for the owner**: facts about this particular business the sources cannot settle (what they handle, how they do a step, addresses, turnaround).
5. **A first outline**: themes and a rough order.

Keep the brief in proportion: at most about 12 findings for a short video. A maker's own documentation is the primary source for its product; say when nothing independent was read.

Cut hard for a short video. A sixty-second introduction has no room for sizes, prices, history or turnaround. The limits of a process weaken a persuasive piece and can wait for another video.

## What Phase 1 writes

| Finding | Goes to |
|---|---|
| Brand identity, promise, audience | `grounding/brand.md` |
| What the business does, its process, address, handles | `grounding/company.md` |
| People and sign-off | `grounding/people.md` |
| Topic research | `grounding/topics/<slug>.md` |
| Colours, fonts, names, handles as data | `brand.json` (+ `provenance`) |
| Look and voice in words | `style-guide.md` |
| Unconfirmed values, stand-ins, questions | `brand.json` `unconfirmed`, `open-items.md` |

Remove a file's unfilled marker only when it holds real content.
