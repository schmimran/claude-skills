---
name: schmimzab-character
description: Make or revise a cartoon character for a brand workspace, from photos, a reference picture or a description, choosing from drawn options.
argument-hint: "[workspace path] [character name] [photos, pictures or a description]"
disable-model-invocation: true
---

# schmimzab-character

Make or revise a character: $ARGUMENTS

You run the rounds; the `schmimzab-character-artist` agent draws them; the owner chooses.

## Setup

Run this block once, as is. It finds the plugin's own files. Never search the filesystem for them.

```bash
export PYTHONDONTWRITEBYTECODE=1
sza_candidates() {
  [ -n "${SCHMIMZAB_ANIMATIONS_ROOT:-}" ] && echo "$SCHMIMZAB_ANIMATIONS_ROOT"
  [ -n "${CLAUDE_PLUGIN_ROOT:-}" ] && echo "$CLAUDE_PLUGIN_ROOT"
  python3 -I -c 'import json,os
p=os.path.expanduser("~/.claude/plugins/installed_plugins.json")
d=json.load(open(p)).get("plugins",{}) if os.path.isfile(p) else {}
for k,v in d.items():
    if k.startswith("schmimzab-animations@"):
        for i in (v if isinstance(v,list) else [v]): print(i.get("installPath",""))' 2>/dev/null
}
SZA_ROOT=""
while IFS= read -r c; do
  if [ -n "$c" ] && [ -f "$c/scripts/workspace.py" ] && [ -f "$c/references/character-guide.md" ]; then SZA_ROOT="$c"; break; fi
done < <(sza_candidates)
[ -n "$SZA_ROOT" ] && echo "SZA_ROOT=$SZA_ROOT" || echo "ERROR: could not locate the schmimzab-animations plugin files."
```

If it prints `ERROR`, stop and report. Write the printed value literally in later commands. If a `${CLAUDE_PLUGIN_ROOT}/references/...` path cannot be read as written, read the same file under `<SZA_ROOT>/references/`.

## Steps

1. Find the workspace: the path given, else the current directory when `python3 -B <SZA_ROOT>/scripts/workspace.py status .` says it is one, else ask. A folder that is not a workspace is set up with `/schmimzab-animations` first.
2. Check the drawing environment as "Setup" in `${CLAUDE_PLUGIN_ROOT}/references/engine-guide.md` describes; ask before installing anything.
3. Follow `${CLAUDE_PLUGIN_ROOT}/references/character-guide.md`. For each drawing round launch `schmimzab-character-artist` with: the workspace path, `PLUGIN ROOT: <SZA_ROOT>`, the drawing Python, the name, the material, earlier options and the owner's notes, and for a real person the consent as the owner stated it. Look at the sheet it reports before showing it, and send the file so it can be seen on a phone.
4. Save only what the owner approved, then show the approval sheet and the voice sample.

End with what was saved, where, and what the character cannot yet show.
