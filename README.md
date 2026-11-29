# claude-skills

A Claude Code plugin marketplace. Install it once to get access to all plugins, with updates propagating automatically.

## How It Works

Each plugin in this marketplace is a **slash command** backed by a set of specialized AI agents. You install the marketplace once, and every plugin becomes immediately available in your Claude Code sessions — no per-plugin installation needed. When a plugin is updated, you get the new version automatically on next use.

Plugins are self-contained: each lives in its own directory with its own agents, reference documents, and configuration. They don't share code with each other, so you can install the whole marketplace without worrying about interference between plugins.

## Installation

```bash
/plugin marketplace add https://github.com/schmimran/claude-skills
```

## Available Plugins

| Plugin | Version | Description | Docs |
|--------|---------|-------------|------|
| [feature-creator](plugins/feature-creator/) | 0.12.0 | Feature and bug-fix pipeline — GitHub issues to implementation plans to PRs (handles `feature - ready for claude` and `bug - ready for claude`) | [README](plugins/feature-creator/README.md) |
| [security-scanner](plugins/security-scanner/) | 0.8.0 | Multi-tool security audit for Node.js web apps and Supabase projects — files findings as GitHub Issues with deduplication, reopen on re-detection, and expert advisory comments | [README](plugins/security-scanner/README.md) |
| [docs-steward](plugins/docs-steward/) | 0.8.0 | Docs maintenance pipeline — builds canonical indexes of a repo, audits docs for drift, duplication, orphans, and onboarding gaps, then actively edits docs and opens a PR | [README](plugins/docs-steward/README.md) |
| [bug-sweeper](plugins/bug-sweeper/) | 0.5.0 | Daily bug-discovery sweep for Node.js, Swift, and Kotlin repos — runs build/audit + multi-agent code review, filters false positives, and files confirmed bugs as GitHub Issues for feature-creator to remediate | [README](plugins/bug-sweeper/README.md) |
| [voice-forge](plugins/voice-forge/) | 0.3.0 | Analyze a sent-mail export to produce a data-driven written voice profile, then optionally generate a personalized ghostwriting skill | [README](plugins/voice-forge/README.md) |
| [fullstack-mobile-feature](plugins/fullstack-mobile-feature/) | 0.4.0 | Supervisor-led full-stack mobile feature development — intake, master plan, parallel iOS/Android implementation, cross peer review, and reconciliation on one branch. No PR, no mobile build. | [README](plugins/fullstack-mobile-feature/README.md) |
| [dead-air](plugins/dead-air/) | 0.4.0 | Schmim Knews · Dead Air — turns News Blind Spots dashboard rows (or any topic) into Instagram carousels and reported deep-dive Reels, with a review page and an Airtable log. Never posts or emails. | [README](plugins/dead-air/README.md) |
| [schmimzab-animations](plugins/schmimzab-animations/) | 0.18.1 | Animated 2D explainer videos for websites and social — sets up a per-brand workspace from the brand's existing site, videos and documents, establishes ground truth, writes the outline and storyboards, animates the video with synthesised music and voices, runs review rounds, and makes a release and size variants. In development. | [README](plugins/schmimzab-animations/README.md) |

## What Each Plugin Does

**feature-creator** — Give it a GitHub repository and some labeled issues (features or bugs), and it handles the full development cycle automatically. It reads your codebase, writes a detailed implementation plan for each issue (using a feature template or a bug-fix template depending on the label), checks whether each change is risky (with type-tuned rubrics — bug fixes have a different risk profile than new features), writes the code, runs your tests, opens pull requests with the right conventional-commit type (`feat:` or `fix:`), and — if you want — merges and cleans up. The only time it stops to ask is when it flags something as high-risk, or when you've asked it to pause before the final merge.

**security-scanner** — Runs a multi-tool security audit against a Node.js web app and, when present, its Supabase project. Files findings as labeled GitHub Issues, deduplicates by fingerprint so you don't get the same issue twice, reopens previously closed issues when a scan re-detects them, auto-closes resolved ones, and adds expert advisory comments with root-cause analysis on every new or reopened issue. Findings are filed under its own `security - ready for claude` label, not feature-creator's pickup label — a human reviews them before any implementer touches them.

**docs-steward** — Brings documentation in line with what the code actually does. Builds canonical indexes of the repo (files, symbols, routes, config, doc inventory, recent history), runs six critic personas in parallel to find drift, duplication, stale references, orphan config keys, and onboarding gaps, then actively edits the docs on a feature branch — deleting deprecated content, moving duplicated content to a single canonical home, and fixing stale claims. A manual-reader persona reads the edited corpus before opening a single PR. The PR is never auto-merged.

**voice-forge** — Analyzes your sent-mail archive to build a data-driven written voice profile. You drop your exports (Apple Mail `.mbox`, Outlook `.olm`, or Thunderbird `.mbox`) into a folder; the plugin auto-discovers formats, parses them, computes aggregate stats (greetings, sign-offs, sentence length, punctuation tics, audience and era breakdowns), surfaces examples of intentional writing from your archive, and verifies every quote against the source data before including it. The result is a findings markdown you can keep. A second command turns that findings doc into a `SKILL.md` — a personalized ghostwriting skill that tells Claude how to write in your voice, with a correction layer that overrides generic assistant instincts with your actual measured habits.

**bug-sweeper** — Daily bug-discovery sweep designed to run unattended (typically from a `/schedule` routine in permissions-bypass mode). Runs `npm run build` and `npm audit` in the resolved project root (which need not be the repo root), launches parallel code-review agents across every discovered surface — API, web, iOS, Android — traces a high-risk flow end-to-end, reconciles findings against open `bug` issues, applies a false-positive rubric, and files each confirmed bug as a GitHub Issue labeled `bug - ready for claude` with a severity label. It does **not** propose fixes or modify code — remediation is handled by feature-creator, which picks up the filed issues automatically.

**dead-air** — Builds the @schmimknews "Dead Air" segment: stories that ran at three or more major foreign outlets and at none of the 11 major US outlets. `/dead-air` reads the News Blind Spots Airtable dashboard, picks the day's four stories (lead, new, passed-over and at most one Still-dark), reports each Reel story from primary and Tier-A sources, renders 1080×1350 carousel PNGs and a silent line-by-line Reel MP4 against the Schmim Knews design system, has a QA agent look at every frame, then publishes a dated review page, with a one-tap download of each post's media and captions as a zip (built in the viewer) in a fixed, enforced layout (`2026-11-05_bundle01/slide_01.png`, `video.mp4`, `caption_carousel.txt`, …), and logs an IG Posts row. `/dead-air-reel` does a reported deep dive on any topic with an honest 11-outlet coverage check; `/dead-air-carousel` builds or re-cuts one carousel. Runs fire-and-forget: it takes documented defaults instead of asking, fixes its own copy failures, and ends with a short report. Airtable IDs and artifact URLs live in a private project doc, never in this repo. Code and rules come from the installed plugin or this repo at the release tag `dead-air-v<version>`, with a version-checked project cache as the fallback.

**schmimzab-animations** — Makes animated 2D explainer videos for websites and social media, one brand per workspace folder. `/schmimzab-animations` assesses the brand's workspace, or sets one up for a new brand by asking for its name and whatever already shows it (a website, existing videos, documents, logos) and extracting what those establish without keeping copies of them; earlier videos lead on branding, and values seen in pixels are kept apart from values read as text. It then establishes ground truth from the brand's own site and cited research, records it with its sources, writes a beat-by-beat outline with its open questions inside it, and draws a sketch storyboard of every beat in the brand's colours, fonts and characters; from an approved sketch it makes animation stills and music options, renders drafts with movement and synthesised sound through review rounds, then makes a release and size variants. Every phase can be entered on its own, and recurring decisions carry a policy (permanent, one-off, or ask each run) so an established brand can run with few inputs. In development: 0.18.1 covers every phase, lightly tested; character art and movement are deliberately simple for now.

## Contributing a Plugin

Contribution conventions, plugin structure, and the checklist for adding a new plugin live in [CLAUDE.md](CLAUDE.md). There is no separate CONTRIBUTING.md — CLAUDE.md is the canonical contributor guide for this repo.

## License

[MIT](LICENSE)
