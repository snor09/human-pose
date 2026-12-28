---
name: human-pose
description: Draws precise human figures (SVG/PNG) doing gym exercises, stretches and yoga poses, with readable hands and feet, correct joint angles, equipment and step-by-step frames. Use it whenever someone wants to see, illustrate or correct an exercise, a workout card, a movement sequence, an asana or any body position, in any language ("disegna uno squat", "dibuja una plancha", "how do I do a deadlift?" with a picture, "fix these stick figures"), even if they do not mention this skill. Do not draw human poses by hand in SVG when this skill is available.
license: MIT
compatibility: Python 3.9+. PNG output needs Pillow; SVG needs nothing else.
---

# Human pose

You describe a pose in JSON and `scripts/render.py` computes the body, the contacts and the drawing. Hand-drawn limbs come out with wrong lengths and impossible joints, so let the script do the geometry.

Paths below are relative to this skill's folder.

## Workflow

1. **Find the pose.** Run `python scripts/render.py --list`. It prints every preset with its other names: single poses first, then `asanas/`, then `exercises/`, drawn step by step.
2. **Write the spec** as a UTF-8 JSON file, starting from the preset.
3. **Render a PNG:** `python scripts/render.py spec.json -o out.png`. `-o` can be repeated, for example with an `.svg`.
4. **Read the warnings and look at the PNG.** The warnings catch joints beyond their range, limbs going through each other, missed contacts and lost balance. They cannot tell whether it is the right exercise: only looking does. Compare it with how the movement is really done: what touches the floor, where the knees and elbows point, which way the palms face.
5. **Fix and repeat** until both are clean, then deliver the image. Keep the JSON beside it, so that the user can ask for changes.

## Names in any language

The script knows English names, and Sanskrit ones for asanas. You are the translator: work out which movement the user means and pass the listed name.

| The user says | Preset |
|---|---|
| "stacco da terra", "peso muerto", "Kreuzheben" | `deadlift` |
| "panca piana", "développé couché" | `bench-press` |
| "cane a testa in giù", "下犬式" | `downward-dog` |

- Pick by movement, not by word. A "bridge" in a workout is `glute-bridge`, or `low-glute-bridge` when it must be gentle; in a yoga class it is `bridge`. A "squat" to follow step by step is `bodyweight-squat`; `squat` is only the low position. In the same way the two-step push-up is `floor-push-up`; `push-up` is only the top.
- If nothing in the list is the same movement, build it (see below) and say that it is not a ready-made one. Do not hand over a similar exercise under the requested name: someone may train with it.
- If the name could mean two different movements and the context does not settle it, ask.

## Using a preset

```json
{"preset": "glute-bridge", "body": "female",
 "frames": [{"caption": "Schiena a terra, piedi vicini ai glutei"},
            {"caption": "Solleva il bacino: spalle, anche e ginocchia in linea"}]}
```

- Preset captions are in English. For a user who writes in another language, replace all of them as above, one entry per frame, in order.
- Anything else in the spec changes the preset: `body` (`male` or `female`), `height` in metres, `views`, `pose`, `props`. A frame entry can also change that frame's `pose` or `contacts`; `{}` leaves it as it is. A list, such as `props` or `views`, is replaced as a whole.
- What a frame already sets wins over the top-level `pose`, so change an angle in the frame that uses it.
- Equipment keeps its real size when `height` changes. For very tall or short people, expect warnings about reach and move the equipment.
- PNG captions work in Latin, Greek and Cyrillic letters. For Chinese, Japanese, Korean, Arabic, Hebrew or Indian scripts deliver the SVG, because the browser has the fonts, or put the captions in your text.

Views: `front`, `back`, `left`, `right`, `three-quarter`, `three-quarter-right`, `three-quarter-back`, `top`. Movements that bend forward read best from the `left`; those that open sideways, from the `front` or `three-quarter`.

## Building a new exercise

Read `references/pose-format.md` first: it has every joint with its sign, the contacts, the equipment and worked examples. In short:

- Start from the nearest preset and change a few angles. The files in `presets/` are good models.
- Use 2 or 3 frames: start, end, and a middle one only if the path is not obvious. If the sides alternate, show one and say so in the caption.
- Fix hands and feet with `contacts` rather than by guessing angles.
- Captions say what to do in a few words ("Hips back, heels on the floor").

Movement arrows and highlighted muscles are not available. Show movement with frames and name the muscles in your text.

## When you deliver

Say in one line which exercise and body you drew. If a warning remains, say what it means instead of hiding it. The figures are indicative and do not replace an instructor: mention it when the user has pain, an injury or heavy loads in mind.
