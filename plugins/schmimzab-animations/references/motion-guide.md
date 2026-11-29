# Motion guide

How `scripts/animate.py` turns an approved sketch into films: the sketch's scenes played to time, with transitions, fading captions and character movement, then sound. Which phase does what, and the review and release steps, are in [production-guide.md](production-guide.md).

It needs the drawing environment (see [engine-guide.md](engine-guide.md), which includes the sound packages) and `ffmpeg` 5.1 or later. Ask before installing or upgrading either.

## Order of work

1. `animate.py init <workspace> <video>` copies the latest sketch version's scenes to `source/scenes.py` and writes `source/timeline.json` from each beat's `time` ("4-9 s"). `--sketch N` picks another version; use the one the owner approved. It never overwrites.
2. `animate.py check <workspace> <video>` draws the end of every scene, where everything has arrived, and reports layout faults, captions that show for under 3 s and captions that read faster than 3 words a second.
3. `animate.py render <workspace> <video>` writes `renders/draft-v<N>/`: one film per format, one file per scene under `segments/`, copies of the scenes and timeline, and `report.json`.
4. **Check the film itself** with `produce.py review` (see the production guide), which pulls stills from each film, including during transitions. `video_frames.py still` gets any other moment. Frames show picture only; nobody has watched it play, so say so.
5. **Present** the films with their length, what is rough, and open items.
6. **Sound**, once the picture is worth hearing it on: see "Sound" below.

## The timeline

`source/timeline.json` is the one place timing lives. Sound reads the same file; never keep a second copy of scene lengths.

```json
{
  "version": 1,
  "fps": 30,
  "energy": "mid",
  "scenes": [
    {"beat": 1, "seconds": 4},
    {"beat": 2, "seconds": 5, "transition": {"type": "slide", "seconds": 0.5}},
    {"beat": 3, "seconds": 7, "transition": {"type": "cut"}, "caption": {"in": 1, "out": 6},
     "speech": [{"who": "host", "at": 1, "seconds": 2.5}],
     "energy": "high", "pause": {"at": 5, "seconds": 1.2, "music": "stop"}}
  ]
}
```

| Key | Meaning |
|---|---|
| `fps` | 24, 25, 30 (default), 50 or 60 |
| `energy` | `low`, `mid` or `high`, for the video or for one scene (the scene's wins). Unset behaves as `mid`. |
| `pause` | `at` and `seconds` within the scene, and `music`: `drop` (default), `stop` or `keep`. The picture holds still; the scene's `seconds` includes it. Speech may not overlap it. |
| `rate` | How fast the scene's own movement plays, 0.25 to 4. `retime --scale` sets it. |
| `camera` | A list of camera moves for the scene; see "Camera, transitions and colour" |
| `scenes` | Played in this order, end to end. The film's length is the sum of `seconds`. |
| `beat` | The beat number in `scenes.py` |
| `transition` | `cut`, `dissolve`, `slide`, `wipe` or `iris`, happening in the scene's first moments over the one before. The first scene can only cut; later ones dissolve unless set. A transition without `seconds` takes 0.5 s at low energy, 0.35 s at mid, 0.2 s at high. |
| `caption` | `in` and `out`, in seconds into the scene. Default: from the end of the transition to the end of the scene. |
| `speech` | Who talks when: `who` (a character's folder name), `at` and `seconds` within the scene, and `mood`: `neutral` (default), `happy`, `excited`, `surprised`, `worried`, `frustrated` or `serious`. Mouths follow it; beep voices read the same entries. |

Changing a beat's length moves everything after it and changes the film's length; the outline's times then change too.

Dissolves between two busy scenes can look doubled for a moment. Use `slide`, `wipe`, `iris` or `cut` there. Pick transitions for what they connect and do not use a different one every time.

## Scenes in motion

A scene function is called once per frame with `s.t`, the seconds into the scene's movement (it stands still during a pause and runs at the scene's `rate`), so a scene that ignores `s.t` holds still. During the next scene's transition it is called with `s.t` past its own length. Draw from `s.t` alone: no counters, randomness or state between calls, because frames are drawn out of order and in separate processes.

`s.caption(text)` stays the way to caption a beat. In a film the engine holds it back and draws it above the transition.

## Movement

In a film every character breathes and blinks on its own rhythm, and talks (mouth, slight head tilt) during its `speech` entries. A pose that sets `talk`, `blink`, `stretch` or `tilt` overrides that. The rest is written into `source/scenes.py`; in a sketch still, each of these shows its finished state, so the same file still draws a storyboard.

| Call | Does |
|---|---|
| `with s.appear(at, cx, cy, how='pop'):` | Everything drawn inside arrives at `at` seconds: `pop` grows from `(cx, cy)`, `rise` moves up, `fade` fades |
| `s.character(..., arms=s.gesture('down', 'wave', at))` | Arms ease from one named pose to another |
| `s.character(..., mood=s.feel('neutral', 'worried', at))` | The face changes mid-scene |
| `s.character(..., turn=s.move(0, 0.8, at), gaze=1, lean=3)` | Head turn, eye direction, body lean |
| `s.move(start, end, at, seconds)` | A number that eases, for positions and sizes |
| `s.progress(at, seconds)` | The bare 0 to 1 |

```python
with s.appear(1.4, x, y):
    s.label('Protected', x, y)
s.character('host', 400, s.L.ground, arms=s.gesture('down', 'point', 0.8))
```

Give a viewer time: labels arrive one or two at a time and the last one lands well before the scene ends. Space them by `s.gap` (1.6 s at low energy, 1.0 s at mid, 0.7 s at high), as in `s.appear(0.5 + 2 * s.gap, x, y)`. Match gestures and faces to the moment, a change every few seconds on whoever the viewer should watch. Leave `seconds` off `appear`, `move`, `progress`, `gesture` and `feel` so they settle faster or slower with the energy; energy also sets how big breathing, head tilt and the arrival overshoot are.

## Camera, transitions and colour

**Camera** moves go in the timeline, timed like the scene's own movement:

```json
"camera": [{"at": 0, "seconds": 3, "zoom": 1.35, "x": 0.65, "y": 0.55},
           {"at": 2.2, "seconds": 0.8, "shake": 9}]
```

`zoom` (1 to 3) and the point looked at, `x` and `y` (fractions of the frame), ease from wherever the camera is; a move of almost no length (0.05) is a cut to that view. `shake` rattles for the move's length. The view never shows past the frame, captions stay put, and a close view is allowed to crop people and props (cropped text is still reported). Use cameras for pressure and punctuation: a slow push-in as things pile up, a pan between speakers, one short shake at the peak. Positions are per frame, so check each format.

**Transitions** can be given a brand's look. In `brand.json` (or inside a named look):

```json
"transitions": {"wipe": {"angle": 45, "color": "accent", "band": 260}}
```

`angle` tilts a wipe's edge (-70 to 70 degrees), `band` leads it with a strip of `color` that many pixels wide, `reverse` runs a wipe or slide right to left; `color` also colours an iris rim. The same keys on one timeline `transition` override the brand for that cut.

**Draining colour:** `with s.grey(s.progress(0.1, 0.4)):` greys everything drawn inside, in a film or a still. Draw whoever stays in colour outside the block.

## Re-rendering part of a film

```bash
animate.py render <workspace> <video> --only 4,7 --from 2
```

renders beats 4 and 7, redraws any scene that transitions from them, and copies the rest from draft 2. It refuses when a copied scene's timing has changed. It **cannot** tell that the code, characters or brand behind a copied scene changed: use it only when the edit is confined to the listed beats, and render everything before presenting a draft as final.

## Sound

Beep voices and effects are synthesised. Music is one of three synthesised styles or the brand's own theme, and the brand's chimes, stings and effects can be placed on any beat. Nothing is downloaded.

1. `animate.py music <workspace> <video>` (or with `--draft N` once there is one) writes each option as audio alone: any theme clips, then the styles `calm`, `bright` and `steady`, each with the brand's placed clips. Send all of them and let the owner choose. What a headless run may do is in [production-guide.md](production-guide.md).
2. `animate.py sound <workspace> <video> --draft N --music calm` mixes and writes copies of the draft's films with sound, in `renders/draft-vN/sound-vM/`. Picture is copied, never re-encoded.
3. Read `report.json`: peak, loudness (LUFS), how far the voices sit over the music while talking (aim 10 to 16 dB), and any issue.

Voices follow the timeline's `speech`. A mood changes the babble's pitch, swing, pace and roughness, and the character wears the matching face while speaking unless the scene sets `mood` itself. Give every speech entry the mood the moment calls for; adjust from the owner's feedback on drafts. Effects come from wipe, slide and iris transitions and from each `s.appear`. A character's voice pitch is set with `voice_pitch` (a MIDI note, 36 to 84) in its `character.json`; unset voices are spread apart from the others automatically, and the report warns when two set ones are nearly alike. Save a voice the owner likes to its `character.json` so it stays the same between videos.

`source/sound.json`, all optional:

```json
{"music": "calm", "energy": {"3": "low", "10": "high"}, "effects": true,
 "place": [{"clip": "chime", "beat": 12, "at": 0.4, "gain_db": -2}], "brand_clips": true}
```

The video's energy sets the tempo (96, 120 or 128 beats a minute), and each beat's energy sets how loud and busy it is; with no energy set the style keeps its own tempo and an even level. `energy` here overrides, for the music only, how full and loud a beat sounds. Without it the music follows the timeline's energy, one step quieter on the first and last beats. Pauses lower or stop the music as the timeline says. Changing sound settings needs only a new `sound` run. Changing the timeline needs a new render first, because sound follows the draft's own copy.

## The one spoken line

Characters babble. A real voice is used only for a punctuating line, usually the closing one, with one speaker per brand:

```json
{"line": {"beat": 14, "at": 1.0, "text": "Better Mondays start here.", "take": null}}
```

- With `take` null, a **placeholder** is spoken by the Mac's built-in `say`, using `brand.json` `sound.speaker` (a `say -v` voice name) or the system voice. It is for hearing timing only. Apple's licence limits these voices to personal, non-commercial use: **tell the owner, and `release` refuses any mix that holds one**, with no override.
- The owner records the line; add it with `workspace.py add-clip --role line`, set `take` to its id and run `sound` again.
- Caption the words in the scene as usual. The music dips under the line. The picture never retimes itself: an overrun is reported with the `retime` that fits it.
- Without a Mac there is no placeholder; ask for the recording.

## The brand's own audio

Clips live in the workspace, added once:

```bash
workspace.py add-clip <workspace> <file> --id theme --role theme --rights "made for the brand; confirmed by the owner, 2026-01-31" --from 12.5 --to 40
```

Roles are `theme` (can be the music), `chime`, `sting`, `effect` and `line`. `--from` and `--to` cut a passage, from an audio file or from a video's soundtrack; a cut from a finished video carries whatever else was mixed into it, so say so. The source file is never changed. **Ask who may use the audio and record the answer in `--rights`; never add third-party or downloaded music.** A clip is never replaced: add a new name.

- **Theme as music:** `--music <id>`. It repeats to the film's length, follows each beat's energy in level, leaves its own quiet passages alone, and obeys pauses. Choose cut times that loop well; the tool does not find bar lines.
- **Clips on beats:** `place` in `sound.json`, timed in seconds into the beat, so they move with retiming. Each is levelled to sit above the music, then adjusted by `gain_db`.
- **Standing brand rules:** `brand.json` `sound` holds `opening` and `closing` (clip ids placed at the start of the first and last beats) and `clips_over_music_db` (default 3). When the owner asks for a level change that should last, edit these and say so; a one-video change goes in `sound.json`. `"brand_clips": false` leaves the opening and closing clips out of one video.

The report lists what was placed and every level change; `release` refuses if a clip used by the mix has since changed.

**Nobody making the video can hear it.** Say so every time. The numbers show that levels and timing are in range, not that it sounds good.

## What the checks do not cover

Layout checks run on every rendered frame but see only what goes through the stage helpers, and not what a transition puts on top of what. Pace, readability in motion and whether movement looks right need a person watching.
