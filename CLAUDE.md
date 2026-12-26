# CLAUDE.md

Rules for working in this repository.

## How to work (CRITICAL)

Think first, then build. Do not improvise.

1. **Understand the problem.** Read the code involved, check what you are assuming, and be able
   to say in a sentence or two what is wrong or wanted. If the request is unclear, ask.
2. **Think through the solution.** Your first idea is one candidate, not the answer. Look for
   what would prove it wrong, and compare it with a real alternative before choosing. Have an
   opinion, but assume it could be wrong and that one you disagree with could be right.
3. **What is ruled out stays out.** Once Imran or the evidence rejects an option, stop
   proposing it. Raise it again only if a new fact changes the picture, and name that fact.
4. **Keep it simple, and reduce where you can.** Make the smallest change that solves the
   problem. Prefer reusing or deleting code to adding it, within the code the task touches.
   Suggest larger cleanups instead of doing them. No unrequested features or options.
5. **Implement carefully, then check it.** Decide beforehand how you will know it works, and
   run that check before saying it does.

**When investigating a bug, never implement a fix without explicit approval**, not even one you
have suggested and nobody has rejected. Diagnose, present options, and wait for a clear "go
ahead". If Imran redirects the conversation, treat that as a no. This covers configuration and
data as well as code.

**When you find a real bug while doing something else, confirm it in the code first.** If it is
unrelated to the task, open a GitHub issue and carry on. If it is related to the task or affects
future work, raise it with Imran.

## Docs ship with the code

- Correct every doc and comment that describes what you changed, in the same pull request.
  Search for the names and values you changed; one updated doc is rarely all of them.
- If you find a doc or comment that contradicts the code, correct it in the same branch. This
  needs no approval, and guidance to keep changes "surgical" does not apply to it. If the code
  looks like the mistake, leave it and treat it as a bug found along the way.
- Write the current rule, not its history, in one place. Keep this file under 200 lines;
  detail about one plugin goes in that plugin's README or `references/`.

## What this is

A **public** Claude Code plugin marketplace. `.claude-plugin/marketplace.json` lists the plugins,
and each one is self-contained and independently installable under `plugins/<name>/`:

| Path in a plugin | What it holds |
|---|---|
| `.claude-plugin/plugin.json` | Manifest, with the plugin's version |
| `commands/` | Slash commands the user runs. Orchestrators that launch the agents |
| `agents/` | Specialised workers. One agent, one responsibility |
| `references/` | Guides, templates and rubrics the commands and agents read |
| `scripts/`, `tests/` | Only where a plugin ships code |
| `README.md` | What the plugin does and how to use it |

Each agent's `description`, and the opening lines of each reference and script, say what the file
is for. Keep them true. Two folders are not plugins:

- `docs/` is the website at apps.schmim.com. Its `renderadmin` pages are copied here, straight to
  `main`, by a workflow in `schmimran/schmim_RenderAdmin`. Edit them there, never here.
- `scratch/schmimzab-animations/` is temporary build notes, deleted when that plugin is finished.

**This repo is public.** Never commit dead-air's Airtable IDs or artifact URLs (they live in its
private project doc `dead-air/settings/config.md`), or any brand, client or personal content from
a schmimzab-animations workspace.

## Rules for every plugin

1. **Keep plugins isolated.** Nothing in a plugin may refer to files outside its own directory, and
   plugins share no code.
2. **Bump the version on every edit to a plugin**, documentation included: patch for wording, minor
   for behaviour. Installed copies are cached by version number, so an unbumped edit leaves them
   silently out of date. The same number goes in three places: the plugin's `plugin.json`,
   `marketplace.json` and the root `README.md` table.
3. **Write every path to a bundled file as `${CLAUDE_PLUGIN_ROOT}/references/<file>.md`** in
   `commands/` and `agents/`, including bare filenames in a `Load:` list. A relative path resolves
   against the user's repo, misses, and sends the model searching the disk. For the same reason,
   don't describe a location in prose ("sibling of this file"). Links inside `references/` and
   READMEs stay relative.
4. **Agents that use bundled files carry this block, verbatim, right after the frontmatter:**

   ```markdown
   > **Reference files.** `${CLAUDE_PLUGIN_ROOT}/references/...` paths below are absolute.
   > If one cannot be read, stop and report the path — never search the filesystem for it.
   ```

   Commands don't carry it, because the variable has been reported to expand to nothing in a
   command body ([#9354](https://github.com/anthropics/claude-code/issues/9354)). A command that
   must have a file at runtime finds the plugin root in `installed_plugins.json`, never with `find`.
5. **Never put untrusted text in a shell string.** Pass issue titles, plan text and error messages
   to `gh` with `--body-file`.
6. **Say what you are adding and why** before adding a file, directory or environment variable.

Check rule 3 after editing a command or agent. This must print nothing:

```bash
python3 - <<'EOF'
import glob, os, re
for d in sorted(glob.glob("plugins/*/")):
    refs = {os.path.basename(f) for f in glob.glob(d + "references/*.md")}
    for f in glob.glob(d + "commands/*.md") + glob.glob(d + "agents/*.md"):
        for i, line in enumerate(open(f), 1):
            for r in refs:
                if re.search(r'`(?<!/)' + re.escape(r) + r'`', line) \
                   or re.search(r'(?<![/`])references/' + re.escape(r), line):
                    print(f"{f}:{i}  {r}")
EOF
```

### Writing commands and agents

- Names are lowercase with hyphens, and a plugin's directory matches the `name` in its manifest.
- Keep each `description` under 200 characters. Agents also need `name` and `tools`.
- Set `disable-model-invocation: true` on commands with destructive side effects and on agents that
  only their command should launch.
- Use `model: sonnet` for analysis and planning, and `model: opus` for writing code.
- Move long reference material into `references/` instead of the agent file.

### Adding a plugin

Finish all of these in one pull request: the manifest, commands, agents and references; a plugin
`README.md`; an entry in `marketplace.json`; a row in the root `README.md` table. Then run the
rule 3 check.

## Plugins that use GitHub issues

- **Never modify an issue's body.** Plans, risk notes and errors go in comments.
- **Keep the comment markers exact** (`<!-- claude-feature-planner-v1 -->` and the rest, listed in
  the [feature-creator README](plugins/feature-creator/README.md)). Later agents find comments by
  them.
- **Never work out a target repo's branch names from the prose of its CLAUDE.md.** They come from
  an explicit flag or that repo's `.claude/repo-profile.md`. Reading prose was tried and broke.
- **A person sits between a security scan and any code change.** security-scanner files under its
  own labels, and feature-creator skips `security` issues unless run with `--include-security`.
  Never route scan results into another plugin's pickup label.
- A new plugin that files issues gets its own `<type> - ready for claude` label.

### Prerequisites

`gh` must be installed and signed in. Each plugin's README has the commands that create its labels.
For labels that plugins share (`feature - ready for claude` and the `bug - *` set), the colours and
descriptions in feature-creator's README are canonical.

## Branches

Changes move one way: `integration` → `stage` → `main`. The GitHub default branch is `stage`,
so new plugin installs come from `stage`. The website is published from `main`.

- Cut every feature and fix branch from `integration` and merge it back by pull request. Never
  open a feature pull request straight into `stage`.
- Promote in bulk with an `integration` → `stage` pull request, then `stage` → `main`.
- Use Conventional Commits, one branch per change.

## Testing

Most plugins are markdown, with nothing to build. To try one:
`claude --plugin-dir /path/to/claude-skills/plugins/<name>`.

**schmimzab-animations:** after changing its `scripts/` or `references/templates/`, run every
`check_*.py` in its `tests/`. `check_workspace.py` and `check_video_frames.py` need only the
standard library (the second also ffmpeg); the rest need the environment from
`scripts/requirements.txt`. Tests skip what they cannot run, so read the output.

```bash
for t in plugins/schmimzab-animations/tests/check_*.py; do ~/.schmimzab/venv/bin/python -B "$t" || echo "FAILED $t"; done
```

**dead-air:** after changing its `scripts/` or `tests/fixtures/`, run the command below. It needs
Playwright with Chromium (in a throwaway environment), ffmpeg, npm and git.

```bash
DEAD_AIR_PYTHON=/path/to/python-with-playwright plugins/dead-air/tests/run-fixture.sh
```

Run Python as `python3 -B`, and never leave `__pycache__/` in the repo.

### Releasing dead-air

Without a local install, dead-air fetches its own code by release tag, so a release has two steps:

1. Bump the version in the usual three places **and** `DEAD_AIR_VERSION` in all three of its command
   files. A fixture test fails if they differ.
2. After the merge, tag the merge commit `dead-air-v<version>` and push the tag. Without it, runs
   fall back to `main` and report a version mismatch.
