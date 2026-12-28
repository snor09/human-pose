"""Contacts: move the limbs so that hands and feet reach exact points (two-bone IK).

The result is written back as joint angles, so that drawing and checks need nothing else.
"""
from math import acos, asin, atan2, degrees

from .skeleton import ANKLE_HEIGHT, FOREARM, SHANK, THIGH, UPPER_ARM, PoseError, solve
from .vec import add, apply, chain, cross, dot, length, mul, rx, ry, sub, unit

KINDS = ("foot", "toes", "hand")
PALM_HALF = .0132               # from the wrist axis to the skin of the palm
GRIP = (.027, -.062, 0)         # centre of a held bar in the hand's axes, x towards the palm
ROUNDS = 12                     # the shoulder blade moves with the arm, so reaching is repeated


def numbers(value, count):
    return isinstance(value, list) and len(value) == count and all(
        isinstance(v, (int, float)) and not isinstance(v, bool) for v in value)


def normalise_contacts(contacts, start=None):
    """{'foot_l': 'floor', a prop's name or [x, y, z]}; 'foot' sets both sides, null removes a contact."""
    if not isinstance(contacts, dict):
        raise PoseError(f"contacts: expected a mapping, got {contacts!r}")
    out = dict(start or {})
    for key in sorted(contacts, key=lambda k: k[-2:] in ("_l", "_r")):
        value, sided = contacts[key], key[-2:] in ("_l", "_r")
        kind = key[:-2] if sided else key
        if kind not in KINDS:
            raise PoseError(f"unknown contact '{key}', use one of {', '.join(KINDS)}")
        if not (numbers(value, 3) or value is None or isinstance(value, str)):
            raise PoseError(f"contact {key}: expected \"floor\", the name of a prop or [x, y, z] in metres, got {value!r}")
        for name in [key] if sided else [f"{kind}_l", f"{kind}_r"]:
            out.pop(name, None)
            if value is not None:
                if kind != "hand":               # a foot stands on its sole or on its toes, not both
                    out.pop({"foot": "toes", "toes": "foot"}[kind] + name[-2:], None)
                out[name] = value
    return out


def _transpose(m):
    return tuple(zip(*m))


def _between(a, b):
    """The smallest rotation taking direction a to direction b."""
    a, b = unit(a), unit(b)
    (x, y, z), c = cross(a, b), dot(a, b)
    k = 1 / max(1 + c, 1e-9)
    return ((c + x * x * k, x * y * k - z, x * z * k + y),
            (x * y * k + z, c + y * y * k, y * z * k - x),
            (x * z * k - y, y * z * k + x, c + z * z * k))


def _asin(v):
    return degrees(asin(max(-1.0, min(1.0, v))))


def _reach(pose, joints, limb, side, target, H):
    """Bend one limb so that its end joint lands on target. The knee or elbow keeps its side."""
    k = 1 if side == "l" else -1
    root, mid, parent, a, b, sign = (
        ("hip", "knee", "pelvis", THIGH * H, SHANK * H, 1) if limb == "leg" else
        ("shoulder", "elbow", "thorax", UPPER_ARM * H, FOREARM * H, -1))
    start, rot = joints[f"{root}_{side}"]
    way = sub(target, start)
    d = max(abs(a - b) + 1e-6, min(a + b - 1e-6, length(way)))
    bend = 180 - degrees(acos((a * a + b * b - d * d) / (2 * a * b)))
    now = apply(rot, add((0, -a, 0), apply(rx(sign * bend), (0, -b, 0))))
    m = chain(_transpose(joints[parent][1]), _between(now, way), rot)
    pose[f"{mid}_{side}"]["flexion"] = bend
    # m = rx(-flexion) rz(k abduction) ry(k rotation)
    pose[f"{root}_{side}"].update(flexion=-degrees(atan2(m[2][1], m[1][1])),
                                  abduction=k * -_asin(m[0][1]),
                                  rotation=k * degrees(atan2(m[0][2], m[0][0])))


def _turn_foot(pose, joints, side, up):
    """Turn the ankle until the foot's own up axis is `up`; the heading follows the leg."""
    k = 1 if side == "l" else -1
    x, y, z = apply(_transpose(joints[f"knee_{side}"][1]), up)
    pose[f"ankle_{side}"].update(flexion=degrees(atan2(-z, y)), inversion=k * _asin(x))


def _turn_hand(pose, joints, side, x, y):
    """Turn forearm and wrist until the hand's own x and y axes point along x and y."""
    k = 1 if side == "l" else -1
    m = chain(_transpose(joints[f"elbow_{side}"][1]), _transpose((x, y, cross(x, y))))
    # m = ry(-k pronation) rz(-k flexion) rx(-deviation)
    # With an upright forearm, pronation and deviation are the same turn: leave it to pronation.
    # Past the wrist's range the hand stays a little off instead of twisting.
    dev = 0.0 if abs(m[1][0]) > .97 else max(-20.0, min(30.0, degrees(atan2(-m[1][2], m[1][1]))))
    m = chain(m, rx(-dev))
    pron = degrees(atan2(m[0][2], m[2][2]))
    m = chain(ry(-pron), m)
    pose[f"elbow_{side}"]["pronation"] = -k * pron
    pose[f"wrist_{side}"].update(flexion=-k * degrees(atan2(m[1][0], m[0][0])), deviation=-dev)


def grip_point(joints, side, H):
    """The centre of whatever this hand is holding."""
    pos, rot = joints[f"wrist_{side}"]
    return add(pos, apply(rot, mul((GRIP[0] * (-1 if side == "l" else 1), *GRIP[1:]), H)))


def touch(joints, name, flat, H):
    """Where the figure touches with this contact, and the joint that carries it."""
    kind, side = name.split("_")
    if kind == "toes":
        return joints[name][0], joints[f"ankle_{side}"][0]
    if kind == "foot":
        pos, rot = joints[f"ankle_{side}"]
        return add(pos, apply(rot, (0, -ANKLE_HEIGHT * H, 0))), pos
    pos = joints[f"wrist_{side}"][0]
    return (add(pos, (0, -PALM_HALF * H, 0)) if flat else grip_point(joints, side, H)), pos


def aim(contacts, joints, tops, bars, planted, H):
    """Turn contacts into goals {name: (point, direction, how)}.

    tops: {surface: height}. bars: {barbell: (left hand point, right hand point)}.
    planted: {contact: point} from the previous frame, kept where it was.
    how: "flat" on a surface, "bar" around a barbell, "free" with the wrist as posed.
    """
    goals = {}
    for name, at in contacts.items():
        kind, side = name.split("_")
        direction = (0.0, 1.0, 0.0)
        if kind == "toes":                       # the heel stays as high as posed
            direction = apply(joints[f"ankle_{side}"][1], (0, 1, 0))
        elif kind == "hand":                     # flat hands keep their heading
            ahead = apply(joints["pelvis"][1], (0, 0, 1))
            way = apply(joints[f"wrist_{side}"][1], (0, -1, 0))
            direction = next((unit((v[0], 0.0, v[2])) for v in (way, ahead) if length((v[0], 0, v[2])) > .1),
                             (0.0, 0.0, 1.0))
        if isinstance(at, list):
            goals[name] = tuple(at), direction, "free"
        elif at in tops:
            spot = planted.get(name) or touch(joints, name, True, H)[0]
            goals[name] = (spot[0], tops[at], spot[2]), direction, "flat"
        elif at in bars and kind == "hand":
            left, right = bars[at]
            # the thumbs point at each other
            goals[name] = ((left, unit(sub(right, left)), "bar") if side == "l" else
                           (right, unit(sub(left, right)), "bar"))
        else:
            raise PoseError(f"contact {name}: '{at}' is not \"floor\" or a prop it can touch, "
                            f"use one of {', '.join([*tops, *(bars if kind == 'hand' else ())])}")
    return goals


def reach(pose, goals, root, height, body):
    """Change `pose` (normalised) in place until the goals hold.

    Returns the joints and {contact: metres still missing}.
    """
    joints = solve(pose, height, root=root, body=body)
    for _ in range(ROUNDS if goals else 0):
        for name, (goal, way, how) in goals.items():
            kind, side = name.split("_")
            spot, carrier = touch(joints, name, how == "flat", height)
            _reach(pose, joints, "arm" if kind == "hand" else "leg", side,
                   add(carrier, sub(goal, spot)), height)
            joints = solve(pose, height, root=root, body=body)
            if kind != "hand":
                _turn_foot(pose, joints, side, way)
            elif how == "flat":                  # palm down, fingers along `way`
                _turn_hand(pose, joints, side, (0.0, 1.0 if side == "l" else -1.0, 0.0), mul(way, -1))
            elif how == "bar":                   # thumb along `way`, hand in line with the forearm
                arm = apply(joints[f"elbow_{side}"][1], (0, 1, 0))
                y = unit(sub(arm, mul(way, dot(arm, way))))
                _turn_hand(pose, joints, side, cross(y, way), y)
            joints = solve(pose, height, root=root, body=body)
            if kind == "toes":                   # the toes lie flat whatever the heel does
                pose[name]["flexion"] = -_asin(apply(joints[f"ankle_{side}"][1], (0, 0, 1))[1])
                joints = solve(pose, height, root=root, body=body)
    return joints, {name: length(sub(goal, touch(joints, name, how == "flat", height)[0]))
                    for name, (goal, _, how) in goals.items()}
