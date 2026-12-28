"""Props: furniture and weights, made of the same solids as the body. Sizes are in metres."""
from math import cos, pi, sin

from .contacts import grip_point
from .skeleton import SHOULDER_Y, THORAX_Y, PoseError
from .solids import BOX, Solid
from .vec import add, apply, cross, dot, mul, ry, sub, unit

# width, height of the top, depth; the figure starts at x 0, z 0 and faces +z, and so does a chair
FURNITURE = {"chair": (.42, .45, .42), "bench": (.30, .45, 1.20), "box": (.50, .30, .40),
             "table": (1.20, .74, .70), "wall": (1.60, 2.20, .10)}
WEIGHTS = {"barbell": ("back", "hands"), "dumbbell": ("hand_l", "hand_r", "hands"),
           "kettlebell": ("hand_l", "hand_r", "hands")}          # what they can be attached to
KEYS = {"type", "name", "at", "turn", "size", "grip", "plates"}


def _numbers(value, count):
    return isinstance(value, list) and len(value) == count and all(
        isinstance(v, (int, float)) and not isinstance(v, bool) for v in value)


def normalise_props(props):
    """Returns {name: prop}, with every value checked."""
    if not isinstance(props, list):
        raise PoseError(f"props: expected a list, got {props!r}")
    out = {}
    for p in props:
        kind = p.get("type") if isinstance(p, dict) else None
        if kind not in FURNITURE and kind not in WEIGHTS:
            raise PoseError(f"unknown prop {kind or p!r}, use one of {', '.join([*FURNITURE, *WEIGHTS])}")
        if set(p) - KEYS:
            raise PoseError(f"{kind}: unknown key '{min(set(p) - KEYS)}', use one of {', '.join(sorted(KEYS))}")
        name = p.get("name", kind)
        if name in out:
            raise PoseError(f"two props are called '{name}': give one of them another \"name\"")
        p = {"turn": 0, "grip": .55, "plates": .16, **p}
        if any(not isinstance(p[k], (int, float)) for k in ("turn", "grip", "plates")):
            raise PoseError(f"{name}: turn, grip and plates are numbers")
        if kind in FURNITURE:
            p = {"at": [0, 0], "size": list(FURNITURE[kind]), **p}
            if not _numbers(p["at"], 2) or not _numbers(p["size"], 3) or min(p["size"]) <= 0:
                raise PoseError(f"{name}: \"at\" is [x, z] and \"size\" is [width, height, depth] in metres")
        elif not (p.get("at") in WEIGHTS[kind] or _numbers(p.get("at"), 3)):
            raise PoseError(f"{name}: \"at\" is [x, y, z] in metres or one of {', '.join(WEIGHTS[kind])}")
        out[name] = p
    return out


def over(prop, point):
    """Is the point above the prop's footprint?"""
    x, _, z = apply(ry(-prop["turn"]), (point[0] - prop["at"][0], 0, point[2] - prop["at"][1]))
    return abs(x) <= prop["size"][0] / 2 and abs(z) <= prop["size"][2] / 2


def bar_ends(prop, joints, H):
    """Where the left and the right hand hold a barbell."""
    if prop["at"] == "hands":
        return grip_point(joints, "l", H), grip_point(joints, "r", H)
    if prop["at"] == "back":                     # across the shoulders, behind the neck
        pos, rot = joints["thorax"]
        centre = add(pos, apply(rot, (0, (SHOULDER_Y + .012 - THORAX_Y) * H, -.062 * H)))
        axis = apply(rot, (1, 0, 0))
    else:
        centre, axis = prop["at"], apply(ry(prop["turn"]), (1, 0, 0))
    return add(centre, mul(axis, prop["grip"] / 2)), add(centre, mul(axis, -prop["grip"] / 2))


def _faced(name, frame, rings, fill, faces):
    """A solid whose flat faces are painted one by one, so that its edges show."""
    pos, rot = frame
    layers = []
    for normal, rows, colour in faces:
        n = apply(rot, normal)
        centre = add(pos, apply(rot, (rows[0][1], (rows[0][0] + rows[-1][0]) / 2, rows[0][2])))
        layers.append(([Solid(name, frame, rows, fill=colour, smooth=False, volume=False, line=.7)],
                       (centre, n, True)))
    return Solid(name, frame, rings, fill=fill, smooth=False, layers=layers, line=.8)


def _box(name, frame, centre, size):
    """An axis-aligned box in the prop's own frame."""
    w, h, d = (s / 2 for s in size)
    pos, rot = frame
    e = 1e-4
    rows = [(-h, 0, 0, w, d, BOX), (h, 0, 0, w, d, BOX)]
    faces = [((0, k, 0), [(k * h - e, 0, 0, w, d, BOX), (k * h + e, 0, 0, w, d, BOX)], "prop_top") for k in (1, -1)]
    faces += [((k, 0, 0), [(-h, k * w, 0, e, d, BOX), (h, k * w, 0, e, d, BOX)], "prop_side") for k in (1, -1)]
    faces += [((0, 0, k), [(-h, 0, k * d, w, e, BOX), (h, 0, k * d, w, e, BOX)], "prop") for k in (1, -1)]
    return _faced(name, (add(pos, apply(rot, centre)), rot), rows, "prop", faces)


def _rod(name, centre, axis, radius, half, fill, **kw):
    """A cylinder along `axis`, with flat ends."""
    y = unit(axis)
    x = unit(cross(y, (0, 0, 1) if abs(y[2]) < .9 else (1, 0, 0)))
    frame = centre, tuple(zip(x, y, cross(x, y)))
    if kw:
        return Solid(name, frame, [(k * half, 0, 0, radius, radius) for k in (-1, 1)], fill=fill, smooth=False, **kw)
    ends = [((0, k, 0), [(k * half - 1e-4, 0, 0, radius, radius), (k * half + 1e-4, 0, 0, radius, radius)], fill)
            for k in (1, -1)]
    return _faced(name, frame, [(k * half, 0, 0, radius, radius) for k in (-1, 1)], fill, ends)


def _furniture(name, prop):
    w, h, d = prop["size"]
    frame = (prop["at"][0], 0, prop["at"][1]), ry(prop["turn"])

    def box(centre, size):
        return _box(name, frame, centre, size)
    kind = prop["type"]
    if kind in ("box", "wall"):
        return [box((0, h / 2, 0), (w, h, d))]
    if kind == "bench":
        return [box((0, h - .04, 0), (w, .08, d))] + [
            box((0, (h - .08) / 2, z * (d / 2 - .15)), (w * .8, h - .08, .05)) for z in (-1, 1)]
    top = .04
    legs = [box((x * (w / 2 - .02), (h - top) / 2, z * (d / 2 - .02)), (.04, h - top, .04))
            for x in (-1, 1) for z in (-1, 1)]
    back = [box((0, h + .23, -d / 2 - .02), (w, .46, .04))] if kind == "chair" else []
    return [box((0, h - top / 2, 0), (w, top, d)), *legs, *back]


def _barbell(name, prop, joints, H):
    left, right = bar_ends(prop, joints, H)
    axis, centre = unit(sub(left, right)), mul(add(left, right), .5)
    out = [_rod(name, centre, axis, .014, .92, "metal")]
    if prop["plates"] > 0:
        out += [_rod(name, add(centre, mul(axis, k * .70)), axis, prop["plates"], .03, "plate") for k in (-1, 1)]
    return out


def _dumbbell(name, centre, axis):
    return [_rod(name, centre, axis, .014, .10, "metal")] + [
        _rod(name, add(centre, mul(axis, k * .11)), axis, .055, .04, "plate") for k in (-1, 1)]


def _kettlebell(name, centre, axis, down):
    side = mul(axis, .055)
    ball = add(centre, mul(down, .155))
    y = mul(down, -1)
    frame = ball, tuple(zip(axis, y, cross(axis, y)))
    rows = [(-.092 * cos(pi * t / 8), 0, 0, .095 * sin(pi * t / 8) + .002, .095 * sin(pi * t / 8) + .002)
            for t in range(9)]
    posts = [_rod(name, add(add(centre, mul(side, k)), mul(down, .045)), down, .014, .055, "plate", weld=name)
             for k in (-1, 1)]
    return [Solid(name, frame, rows, fill="plate", weld=name), *posts,
            _rod(name, centre, axis, .014, .062, "plate", weld=name)]


def build_props(props, joints, H):
    out = []
    for name, p in props.items():
        kind, at = p["type"], p["at"]
        if kind in FURNITURE:
            out += _furniture(name, p)
        elif kind == "barbell":
            out += _barbell(name, p, joints, H)
        elif isinstance(at, list):               # lying or standing on its own
            axis = apply(ry(p["turn"]), (1, 0, 0))
            out += _dumbbell(name, at, axis) if kind == "dumbbell" else _kettlebell(name, at, axis, (0, -1, 0))
        else:
            sides = "lr" if at == "hands" else at[-1]
            grips = [(grip_point(joints, s, H), apply(joints[f"wrist_{s}"][1], (0, 0, 1)),
                      apply(joints[f"wrist_{s}"][1], (0, -1, 0))) for s in sides]
            if kind == "dumbbell":               # "hands": one in each
                for s, (centre, axis, _) in zip(sides, grips):
                    out += _dumbbell(f"{name}_{s}", centre, axis)
            else:                                # "hands": one kettlebell held by both
                centre = mul(add(grips[0][0], grips[-1][0]), .5)
                down = unit(add(grips[0][2], grips[-1][2]))
                axis = sub(grips[0][0], grips[-1][0]) if at == "hands" else grips[0][1]
                axis = unit(sub(axis, mul(down, dot(axis, down))))
                out += _kettlebell(name, centre, axis, down)
    return out
