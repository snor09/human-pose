# Pose format

Contents: [spec](#spec) · [joints](#joints) · [contacts](#contacts) · [equipment](#equipment) · [frames](#frames) · [examples](#examples) · [warnings](#warnings)

Metres and degrees. The figure starts at x 0, z 0: **+y is up, +z is where it faces, +x is its own left**.

## Spec

| Key | Value | Default |
|---|---|---|
| `preset` | a name from `--list` | standing at rest |
| `pose` | joints, see below | |
| `contacts` | what hands and feet touch | |
| `body`, `height` | `male` or `female`, metres | male 1.75, female 1.65 |
| `props`, `on` | equipment, and the prop the body rests on | |
| `views` | list of view names | front and left; left with frames |
| `frames` | list of changes, one per step | |
| `size` | height of each picture in pixels | 560 |
| `balance` | `false` skips the balance check, for moving or supported figures | true |
| `ground` | `false` leaves the body in the air, as in a jump; with hand `contacts` it hangs from them, as on a pull-up bar | true |

## Joints

A bare number sets the first angle: `"knee": 90` is `"knee": {"flexion": 90}`. Add `_l` or `_r` for one side; without it both sides are set, mirrored. Everything not given is 0, the figure standing with arms down and palms towards the thighs.

| Joint | Angles, and what a positive value does |
|---|---|
| `pelvis` | `pitch` tips the whole body forward (90 face down, -90 on the back, 180 upside down), `roll` leans it to its left, `turn` turns it to its left |
| `spine`, `neck` | `flexion` curls forward, `side` bends left, `twist` turns left |
| `shoulder` | `flexion` raises the arm forward (90 ahead, 180 overhead), `abduction` raises it sideways, `rotation` turns it outwards, `raise` shrugs, `forward` brings the shoulder forward |
| `elbow` | `flexion` bends, `pronation` turns the palm back (hanging arm) or down (forearm ahead); negative turns it up |
| `wrist` | `flexion` bends towards the palm (-80 is a hand flat on the floor), `deviation` towards the thumb |
| `hip` | `flexion` raises the thigh forward, `abduction` opens it sideways, `rotation` turns knee and foot outwards |
| `knee` | `flexion` bends |
| `ankle` | `flexion` lifts the toes (-50 points the foot), `inversion` turns the sole inwards |
| `toes` | `flexion` bends them up, as on tiptoe |
| `hand` | a shape: `relaxed`, `open`, `fist`, `grip`, `point` |

Hips and shoulders are relative to the trunk. To keep a leg vertical while the pelvis pitches forward by 40, give the hip 40 of flexion. Seen from the side, the thigh's direction is `hip flexion - pelvis pitch` and the shank's is that minus the knee: 0 points straight down, 90 forward.

Lying on the right side is `"pelvis": {"roll": -90}`.

## Contacts

`foot`, `toes` or `hand`, with or without `_l` / `_r`. The limb bends until it touches; `null` removes a contact that the preset has.

| Value | Meaning |
|---|---|
| `"floor"` | sole, toes or palm flat on the floor, below the place where the pose puts it |
| a prop's name | on its flat top (not `wall`), or, for hands, gripping a `barbell` |
| `[x, y, z]` | the ankle side of the sole, the toes or the grip of the hand at that point |

The rest of the body settles on the floor by itself. Pose the limb roughly right first: the knee or elbow keeps the side it already bends to.

## Equipment

`"props": [{"type": "bench", "at": [0, -0.5]}]`. Give a `name` when two are of the same type.

| Type | `at` | Default size: width, height, depth |
|---|---|---|
| `chair` | `[x, z]` | .42 .45 .42, faces +z |
| `bench` | `[x, z]` | .30 .45 1.20 |
| `box` | `[x, z]` | .50 .30 .40 |
| `table` | `[x, z]` | 1.20 .74 .70 |
| `wall` | `[x, z]` | 1.60 2.20 .10 |
| `barbell` | `"back"`, `"hands"` or `[x, y, z]` | `grip` .55 between the hands, `plates` radius .16, 0 for none |
| `dumbbell` | `"hands"` (one each), `"hand_l"`, `"hand_r"` or `[x, y, z]` | |
| `kettlebell` | `"hands"` (one held by both), `"hand_l"`, `"hand_r"` or `[x, y, z]` of the handle | |

All take `turn` in degrees; furniture takes `size`. A 20 kg plate has a radius of .225, so a loaded bar on the floor is at y .225.

`"on": "bench"` rests the body on that prop, which must be under it.

Two ways to hold a bar: let it follow the hands (`"at": "hands"`), or place the bar and add `"contacts": {"hand": "barbell"}` so that the hands go to it. Use the second when the bar's position matters: on the floor, on the back, above the chest.

For a pull-up bar, use a barbell with `"plates": 0` at a fixed point and `"ground": false`, as in `presets/exercises/pull-up.json`. For parallel bars use two of them, one per hand, as in `presets/exercises/dip.json`.

## Frames

Each frame changes the top-level spec: `pose`, `contacts`, `props`, `on`, `preset`, `caption`. Frames do not inherit from each other, so put what is common at the top. A frame's `preset` replaces the top-level one and must be a single pose. A contact that is equal in two consecutive frames stays exactly where it was, and the body moves around it.

## Examples

Overhead press:

```json
{"preset": "standing", "views": ["three-quarter", "left"], "pose": {"hand": "grip"},
 "props": [{"type": "dumbbell", "at": "hands"}],
 "frames": [
  {"pose": {"shoulder": {"flexion": 25, "abduction": 25}, "elbow": 142}, "caption": "Dumbbells at shoulder height"},
  {"pose": {"shoulder": {"flexion": 165, "abduction": 10}, "elbow": 8}, "caption": "Press up without arching the back"}]}
```

Hands on a table, one foot forward:

```json
{"preset": "standing", "props": [{"type": "table", "at": [0, 0.6], "size": [1.2, 0.95, 0.7]}],
 "pose": {"pelvis": 12, "hip_l": 30, "knee_l": 25, "hip_r": 6, "shoulder": 40, "elbow": 30},
 "contacts": {"hand": "table", "foot": "floor"}}
```

## Warnings

| Warning | Usual cure |
|---|---|
| angle beyond what people reach | share the bend with the next joint; for a straight leg, bend the knee a little |
| misses its contact by N cm | move the body or the prop closer, or pose the limb nearer to the target |
| goes through | open the limb, or bend it earlier |
| under the floor | the limb needs a contact, or a smaller angle |
| the weight falls outside the base | shift the hips the other way; on one leg, give the standing hip about -7 of `abduction` |
| points at the viewer | use another view |
