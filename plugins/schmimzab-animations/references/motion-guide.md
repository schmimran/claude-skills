# Motion guide

How `scripts/animate.py` turns an approved sketch into a **silent motion test**: the sketch's scenes played to time, with transitions, fading captions and character movement. It is for judging pace, order and movement. It is not the animation storyboard or the first full draft: the look has not been refined, and there is no sound.

It needs the drawing environment (see [engine-guide.md](engine-guide.md)) and `ffmpeg` on `PATH`. Ask before installing either.

## Order of work

1. `animate.py init <workspace> <video>` copies the latest sketch version's scenes to `source/scenes.py` and writes `source/timeline.json` from each beat's `time` ("4-9 s"). `--sketch N` picks another version; use the one the owner approved. It never overwrites.
2. `animate.py check <workspace> <video>` draws the middle of every scene and reports layout faults and captions that show for under 3 s.
3. `animate.py render <workspace> <video>` writes `renders/draft-v<N>/`: one film per format, one file per scene under `segments/`, copies of the scenes and timeline, and `report.json`.
4. **Check the film itself.** Pull stills with `video_frames.py frames`, and `still` at a transition or two. Frames show picture only; nobody has watched it play, so say so.
5. **Present** the films with their length, that they are silent, what is rough, and what stays to be built.

## The timeline

`source/timeline.json` is the one place timing lives. Later sound work reads the same file; never keep a second copy of scene lengths.

```json
{
  "version": 1,
  "fps": 30,
  "scenes": [
    {"beat": 1, "seconds": 4},
    {"beat": 2, "seconds": 5, "transition": {"type": "slide", "seconds": 0.5}},
    {"beat": 3, "seconds": 7, "transition": {"type": "cut"}, "caption": {"in": 1, "out": 6},
     "speech": [{"who": "host", "at": 1, "seconds": 2.5}]}
  ]
}
```

| Key | Meaning |
|---|---|
| `fps` | 24, 25, 30 (default), 50 or 60 |
| `scenes` | Played in this order, end to end. The film's length is the sum of `seconds`. |
| `beat` | The beat number in `scenes.py` |
| `transition` | `cut`, `dissolve`, `slide`, `wipe` or `iris`, happening in the scene's first moments over the one before. The first scene can only cut; later ones dissolve for 0.35 s unless set. |
| `caption` | `in` and `out`, in seconds into the scene. Default: from the end of the transition to the end of the scene. |
| `speech` | Who talks when: `who` (a character's folder name), `at` and `seconds` within the scene. Mouths follow it; beep voices will read the same entries. |

Changing a beat's length moves everything after it and changes the film's length; the outline's times then change too.

Dissolves between two busy scenes can look doubled for a moment. Use `slide`, `wipe`, `iris` or `cut` there. Pick transitions for what they connect and do not use a different one every time.

## Scenes in motion

A scene function is called once per frame with `s.t`, the seconds into the scene, so a scene that ignores `s.t` holds still. During the next scene's transition it is called with `s.t` past its own length. Draw from `s.t` alone: no counters, randomness or state between calls, because frames are drawn out of order and in separate processes.

`s.caption(text)` stays the way to caption a beat. In a film the engine holds it back and draws it above the transition.

## Movement

In a film every character breathes and blinks on its own rhythm, and talks (mouth, slight head tilt) during its `speech` entries. A pose that sets `talk`, `blink`, `stretch` or `tilt` overrides that. The rest is written into `source/scenes.py`; in a sketch still, each of these shows its finished state, so the same file still draws a storyboard.

| Call | Does |
|---|---|
| `with s.appear(at, cx, cy, how='pop'):` | Everything drawn inside arrives at `at` seconds: `pop` grows from `(cx, cy)`, `rise` moves up, `fade` fades |
| `s.character(..., arms=s.gesture('down', 'wave', at))` | Arms ease from one named pose to another |
| `s.move(start, end, at, seconds)` | A number that eases, for positions and sizes |
| `s.progress(at, seconds)` | The bare 0 to 1 |

```python
with s.appear(1.4, x, y):
    s.label('Protected', x, y)
s.character('host', 400, s.L.ground, arms=s.gesture('down', 'point', 0.8))
```

Give a viewer time: labels arrive one or two at a time, about every 1.4 s, and the last one lands well before the scene ends.

## Re-rendering part of a film

```bash
animate.py render <workspace> <video> --only 4,7 --from 2
```

renders beats 4 and 7, redraws any scene that transitions from them, and copies the rest from draft 2. It refuses when a copied scene's timing has changed. It **cannot** tell that the code, characters or brand behind a copied scene changed: use it only when the edit is confined to the listed beats, and render everything before presenting a draft as final.

## What the checks do not cover

Layout checks run on every rendered frame but see only what goes through the stage helpers, and not what a transition puts on top of what. Pace, readability in motion and whether movement looks right need a person watching.
