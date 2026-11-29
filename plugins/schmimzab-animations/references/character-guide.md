# Character guide

How a brand's character is made or revised, on its own or when a video needs one. The owner chooses from pictures; nothing is saved until they approve.

## Start

Ask once, together, for what is not already given: the character's name and part; the starting point (**photos of a real person**, a **reference picture** of an existing character, or a **description**); and, for a real person, **who has agreed to be drawn and for what use**. Without that consent, stop. Headless: stop; a character needs a person's choice.

## Photos and privacy

- Read photos where they are. Never copy them into the workspace, this plugin or a repository.
- If a format cannot be read, convert a copy into a temporary folder outside the workspace and delete it afterwards.
- A drawn likeness is personal too: commit it to the owner's private workspace repository only on their yes, and never anywhere public.
- Take only what shows how someone looks. Do not guess or record age, origin, health or anything else about the person; match skin, hair and eye colour from the picture as colours.

## What can be drawn

Cut-out cartoon figures in one style, made from the settings in the engine guide: head shape, build, height, skin, hair style and colour, beard, brows, eyes, nose, glasses, freckles, earrings, top, tie, trousers, shoes, lanyard, badge. Recognisable, not a portrait. Say what the settings cannot show (a particular hairline, a tattoo, a face's exact shape) instead of pretending.

## Rounds

1. Write `options.json` in a temporary folder: three or four entries, `{"label": "A  round glasses", "settings": {...}}`, that differ in ways worth choosing between.
2. `produce.py options <workspace> <name> --file options.json`. Look at the sheet yourself first and fix anything broken.
3. Show it. Take the owner's notes; revise the chosen option; repeat until they approve one.
4. Save: write the approved settings to a file, then `workspace.py save-character <workspace> <name> --file <it> --note "<what was chosen and why>"`, adding `--real-person --consent "<who agreed, who says so, for what use>"` for a real person. The earlier version is kept under `versions/`. Remove the character's options sheets that show rejected likenesses of a real person if the owner asks.
5. `produce.py sheet <workspace> <name>` (every mood and pose) and `animate.py voice <workspace> <name>` (the voice in each mood). Show both.
6. **Voice.** It is chosen automatically, clear of the other characters. If the owner wants it higher or lower, set `voice_pitch` (36 to 84) and save again. Save the pitch they accept so it stays the same between videos.
7. Add the name to `brand.json` `characters`.

## Bundles

A **bundle** is a folder holding `character-bundle.json`, with the character's settings, sheet, notes and consent. `workspace.py export-character <workspace> <name> <new folder>` makes one; `workspace.py import-character <workspace> <folder>` adds it to another workspace. When the owner supplies a bundle, alone or inside a folder of material, **import it as it is**: do not redraw it or ask about its look again. Then draw the sheet to check it and add the name to `brand.json` `characters`. A bundle of a real person is personal data: the same privacy rules apply.

A change asked for later starts from the saved settings and goes through the same rounds.
