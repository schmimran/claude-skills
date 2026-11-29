# Pipeline protocol

The contract every phase follows. Layout and field names are in [workspace-spec.md](workspace-spec.md).

## Phases

| # | Phase | Starts when | Produces | Gate to leave |
|---|---|---|---|---|
| 0 | Assess inputs | always | a status report | none |
| 0b | Set up a brand | the folder is missing or empty, or new artifacts are handed over | `config/` tree, filled from the brand's existing site, videos and documents | a brand name |
| 1 | Ground truth and research | a video folder exists | `grounding/`, `style-guide.md`, `brand.json`, `open-items.md` | gaps for **this video** are closed or listed as open items |
| 2 | Outline | Phase 1 approved, skipped, or awaiting approval with nothing blocking | `outline.md` | the owner approves the outline |
| 3 | Sketch storyboard | outline approved | `storyboard/` | the owner approves the sketch |
| 4 | Animation storyboard | sketch approved | `animatic/`, music options | the owner approves the stills and the music |
| 5 | First full draft | stills approved | `renders/`, `source/`, `audio/` | the owner is happy with a draft |
| 6 | Polish | draft approved | variants, `final/` | the owner approves the release candidate, with its variants |

Variants are not a phase: they are asked with the outline (Phase 2), recorded in `state.json`, and built before release. A video made by an earlier version may still list `7-variants`; `status` reports it as `legacy_variants_phase`. Ask the owner what they still need from it.

**Implemented in this version: all phases.** How Phases 4 to 6 work is in [production-guide.md](production-guide.md).

## Entering at a phase

A run may start at any phase with `--phase`. Phase 0 always runs first, because every phase needs to know what the workspace holds. If the requested phase's "starts when" condition is not met, say which earlier gate is open and ask whether to go back to it or continue anyway. Never silently redo an approved phase.

## State

- Mark a phase `in-progress` when work on it starts, `awaiting-approval` when its output has been shown, and `approved` only when the owner has said yes in this conversation.
- Approval is never inferred from silence, from an old conversation, or from a file's contents.
- A phase the owner chooses not to do is `skipped`, with the reason in `brief.md`.

## Questions

- Ask only what the task at hand needs. Never open with a list of questions.
- Phase 0b asks once: the brand name and its short forms, any links, files or folders that already show the brand, and, when the request names no video, what the first one is about. "None" is a complete answer. It ends with a summary of what was found, not with questions about what is blank.
- Phase 1 works from sources first. It stops for the owner only when an answer is needed before an outline can exist; everything else joins the outline's open questions, and one approval covers both phases.
- Phase 2 questions are written **into the outline**, each with a proposed default, and are asked together with the request for feedback on the outline. They are never asked before the outline exists.
- The owner prefers choosing between options to reacting to one proposal. When a decision is about look or sound, show labelled options.

## Overrides and their scope

When a decision in a run differs from `brand.json` (for example, the config says landscape and the owner asks for portrait), do what was asked, then ask once which of these it is:

| Scope | Meaning | Where it is recorded |
|---|---|---|
| `permanent` | The config was wrong or has changed | `brand.json`: update `value`, `policy: permanent` |
| `one-off` | This video only | the video's `state.json` `overrides` |
| `ask-each-run` | Decide per video from now on | `brand.json`: `policy: ask-each-run`, keep the old value as `default` |

Record the answer immediately. Do not carry an unrecorded override into a later phase.

## Updating the config

The config is a living record. During any phase:

- New facts, with sources, go to `grounding/` and `style-guide.md`. Record where each value came from.
- Anything invented for a video, or not yet confirmed, goes to `unconfirmed` in `brand.json` and the "Unconfirmed" section of `style-guide.md`.
- Stand-in content (prices, addresses, wording, handles) goes to `open-items.md` so it is replaced before publishing.
- What the owner corrected or preferred goes to `learnings.md`, dated.
- Edit files in place; never duplicate a fact into a second file.

## Headless runs

`--headless` means nobody is available to answer.

- Use `permanent` values, and the `default` of `ask-each-run` entries.
- Proposed defaults in the outline stand as decided, and are listed as stand-ins.
- Phase gates that need the owner's approval are **not** passed. The run does everything up to the gate, marks the phase `awaiting-approval`, and stops.
- If something has no value and no default, stop cleanly: write what is missing to `open-items.md` and report it. Never invent a value to keep going.
- Phases 4 to 6 have their own headless limits in [production-guide.md](production-guide.md): no approval, no release.
- A headless stop reports, in this order: the phase and status reached, the gate that is waiting, the files to look at or listen to, and the exact answer a person needs to give.
- A missing or empty workspace cannot be scaffolded headless, because the brand name must come from a person. Artifacts named in a headless request for an existing workspace are logged and read as usual.

## Ending a run

Every run ends with a short report: the phase reached, files written or changed (paths relative to the workspace), decisions recorded and their scope, open items added, and what the next run should start with.

## Limits of checking

The maker of these videos cannot hear audio or watch playback. Picture is checked by pulling frames from the finished file; sound is checked by measurement. Say so in every delivery that includes picture or sound. Motion, pacing and how a mix sounds are for a person to judge.
