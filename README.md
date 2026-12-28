# human-pose

An [Agent Skill](https://agentskills.io) that draws people doing exercises and yoga poses, with correct proportions and clearly readable hands and feet.

![The 43 exercises that come with the skill](examples/exercises.png)

Language models draw poor bodies when they write SVG by hand: limbs change length and joints bend the wrong way. Here the model only describes the pose, as joint angles and contact points. A Python script then builds a 3D body, puts hands and feet where they belong, draws it from any side and warns about anything a real body could not do.

## What it does

- **43 gym and mobility exercises** drawn step by step, **37 yoga poses** and 10 basic positions, all ready to use by name.
- **New poses**, built from joint angles or by changing an existing one.
- **Male and female figures** of any height, seen from eight views.
- **Equipment:** barbell, dumbbells, kettlebell, bench, box, chair, table and wall.
- **Checks** for joint limits, balance, missed contacts and limbs going through each other.
- **SVG or PNG** output, with captions.

## Install

You need Python 3.9 or later. PNG output also needs Pillow (`pip install pillow`); SVG needs nothing else.

Copy the folder `skills/human-pose` into your agent's skills folder. For Claude Code that is `~/.claude/skills/` for all your projects, or `.claude/skills/` inside one project.

In Claude Code you can also install it as a plugin:

```
/plugin marketplace add snor09/human-pose
/plugin install human-pose@human-pose
```

## Use

Ask in your own words, in any language:

- "Show me how to do a deadlift, step by step"
- "Disegna una panca piana con una figura femminile e le didascalie in italiano"
- "Draw a warm-up card with cat, downward dog and a lunge"

The agent picks the pose, draws it, looks at the result and corrects it.

The script also works alone:

```
python skills/human-pose/scripts/render.py --list
python skills/human-pose/scripts/render.py pose.json -o pose.png
```

where `pose.json` can be as short as this:

```json
{"preset": "deadlift", "body": "female"}
```

The [pose format](skills/human-pose/references/pose-format.md) lists every joint, contact and piece of equipment.

![The 37 yoga poses that come with the skill](examples/asanas.png)

## Limits

- **The drawings are indicative.** They do not replace an instructor or medical advice.
- Equipment keeps its size when you change the height of the figure, so a very tall or short one may need the equipment moved. The warnings tell you.
- PNG captions work in Latin, Greek and Cyrillic letters. For other scripts use SVG.
- The balance check ignores the weight being lifted, and shoulder rotation is not checked.
- Each picture shows one figure.

## Development

```
python -m unittest discover tests
```

A new exercise is one JSON file in `skills/human-pose/presets/exercises/`. The tests draw it on both bodies and fail if it gives a warning.

## Sources

- Segment lengths: D. A. Winter, *Biomechanics and Motor Control of Human Movement*.
- Joint ranges: American Academy of Orthopaedic Surgeons, as listed by Norkin and White, with a few widened for loaded positions.
- Body shapes: measured on the [MakeHuman](https://github.com/makehumancommunity/makehuman) base mesh, which is CC0.
- Yoga pose names: Wikipedia, [List of asanas](https://en.wikipedia.org/wiki/List_of_asanas).
- Related project: [anidoodle](https://github.com/alexgreensh/anidoodle), whose ideas helped at the start. No code was copied.

## License

[MIT](LICENSE)
