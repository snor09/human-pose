"""Skeleton: body proportions, named joint angles, forward kinematics.

Lengths are fractions of body height. Limb segments follow the anthropometric
table published by D. A. Winter (Biomechanics and Motor Control of Human
Movement), whose upper arm starts at the acromion, .014 above the joint centre;
joint-centre widths were measured on MakeHuman (CC0), and the spine split is our own simplification.
"""
from math import acos, degrees

from .vec import IDENTITY, add, apply, chain, mul, rx, ry, rz

UPPER_ARM, FOREARM, HAND = 0.186 - 0.014, 0.146, 0.108
THIGH, SHANK, FOOT = 0.245, 0.246, 0.152
ANKLE_HEIGHT = 0.039
HIP_HEIGHT = THIGH + SHANK + ANKLE_HEIGHT      # 0.530
# hip and shoulder joints: distance from the midline; how far the shoulders sit forward
BODIES = {"male": {"hip": .057, "shoulder": .105, "forward": .004, "height": 1.75},
          "female": {"hip": .050, "shoulder": .094, "forward": -.003, "height": 1.65}}
LUMBAR_Y, THORAX_Y = 0.570, 0.640              # standing heights
SHOULDER_Y, NECK_Y, HEAD_Y = 0.804, 0.832, 0.874
BALL_Z = 0.076                                 # ankle to ball of the foot
PALM = 0.054

# joint -> accepted angles; the first one is used when a bare number is given
JOINTS = {
    "pelvis": ("pitch", "roll", "turn"),
    "spine": ("flexion", "side", "twist"),
    "neck": ("flexion", "side", "twist"),
    "shoulder": ("flexion", "abduction", "rotation", "raise", "forward"),
    "elbow": ("flexion", "pronation"),
    "wrist": ("flexion", "deviation"),
    "hip": ("flexion", "abduction", "rotation"),
    "knee": ("flexion",),
    "ankle": ("flexion", "inversion"),
    "toes": ("flexion",),
}
CENTRAL = ("pelvis", "spine", "neck")
HAND_SHAPES = ("relaxed", "open", "fist", "grip", "point")


class PoseError(ValueError):
    """The pose description itself is wrong (unknown name, bad value)."""


def _rest():
    out = {j: dict.fromkeys(a, 0.0) for j, a in JOINTS.items() if j in CENTRAL}
    for j, angles in JOINTS.items():
        if j not in CENTRAL:
            for s in "lr":
                out[f"{j}_{s}"] = dict.fromkeys(angles, 0.0)
    out["hand_l"] = out["hand_r"] = "relaxed"
    return out


def normalise(pose, start=None):
    """Expand shorthand: 'knee' sets both sides, a bare number sets the main angle.

    start: an already normalised pose to change, instead of standing at rest.
    """
    if start:
        out = {j: dict(a) if isinstance(a, dict) else a for j, a in start.items()}
    else:
        out = _rest()
    if not isinstance(pose, dict):
        raise PoseError(f"pose: expected joints with angles, got {pose!r}")
    # both-sides entries first, so that a one-sided entry refines them
    for key in sorted(pose, key=lambda k: k[-2:] in ("_l", "_r")):
        value = pose[key]
        sided = key[-2:] in ("_l", "_r")
        base = key[:-2] if sided else key
        if base == "hand":
            if value not in HAND_SHAPES:
                raise PoseError(f"{key}: unknown hand '{value}', use one of {', '.join(HAND_SHAPES)}")
        elif base not in JOINTS or (sided and base in CENTRAL):
            raise PoseError(f"unknown joint '{key}', use one of {', '.join([*JOINTS, 'hand'])}")
        targets = [key] if sided or base in CENTRAL else [f"{base}_l", f"{base}_r"]
        for t in targets:
            if base == "hand":
                out[t] = value
                continue
            angles = value if isinstance(value, dict) else {JOINTS[base][0]: value}
            for name, deg in angles.items():
                if name not in JOINTS[base]:
                    raise PoseError(f"{key}: unknown angle '{name}', use one of {', '.join(JOINTS[base])}")
                if isinstance(deg, bool) or not isinstance(deg, (int, float)):
                    raise PoseError(f"{key}.{name}: expected degrees, got {deg!r}")
                out[t][name] = float(deg)
    return out


def elevation(arm):
    """Degrees between a hanging arm and this upper-arm rotation (relative to the chest)."""
    return degrees(acos(max(-1.0, min(1.0, arm[1][1]))))


def solve(pose, height=1.75, root=None, facing=0.0, body="male"):
    """Forward kinematics. `pose` must be normalised.

    Returns {joint: (position, rotation)}. Every rotation maps the joint's local
    axes to the world; at rest they coincide with the figure's own axes.
    """
    H = height
    hip_half, shoulder_half = BODIES[body]["hip"], BODIES[body]["shoulder"]
    front = BODIES[body]["forward"]
    out = {}

    def child(parent, name, offset, rotation=IDENTITY):
        p, r = out[parent]
        out[name] = (add(p, apply(r, mul(offset, H))), chain(r, rotation))

    a = pose["pelvis"]
    out["pelvis"] = (root or (0.0, HIP_HEIGHT * H, 0.0),
                     chain(ry(facing + a["turn"]), rx(a["pitch"]), rz(-a["roll"])))
    a = pose["spine"]
    half = chain(ry(a["twist"] / 2), rx(a["flexion"] / 2), rz(-a["side"] / 2))
    child("pelvis", "lumbar", (0, LUMBAR_Y - HIP_HEIGHT, 0), half)
    child("lumbar", "thorax", (0, THORAX_Y - LUMBAR_Y, 0), half)
    a = pose["neck"]
    half = chain(ry(a["twist"] / 2), rx(a["flexion"] / 2), rz(-a["side"] / 2))
    child("thorax", "neck", (0, NECK_Y - THORAX_Y, front), half)
    child("neck", "head", (0, HEAD_Y - NECK_Y, 0.008), half)

    for s, k in (("l", 1), ("r", -1)):          # k mirrors X
        a = pose[f"shoulder_{s}"]
        arm = chain(rx(-a["flexion"]), rz(k * a["abduction"]), ry(k * a["rotation"]))
        # the shoulder blade follows a rising arm, about 1 degree in 5 past 40
        lift = apply(rz(k * (a["raise"] + max(0.0, elevation(arm) - 40) * .2)), (k * shoulder_half, 0, 0))
        lift = apply(ry(-k * a["forward"]), lift)
        child("thorax", f"shoulder_{s}", add((0, SHOULDER_Y - THORAX_Y, front), lift),
              arm)
        a = pose[f"elbow_{s}"]
        child(f"shoulder_{s}", f"elbow_{s}", (0, -UPPER_ARM, 0), rx(-a["flexion"]))
        pron = ry(-k * a["pronation"])
        a = pose[f"wrist_{s}"]
        child(f"elbow_{s}", f"wrist_{s}", (0, -FOREARM, 0),
              chain(pron, rz(-k * a["flexion"]), rx(-a["deviation"])))

        a = pose[f"hip_{s}"]
        child("pelvis", f"hip_{s}", (k * hip_half, 0, 0),
              chain(rx(-a["flexion"]), rz(k * a["abduction"]), ry(k * a["rotation"])))
        child(f"hip_{s}", f"knee_{s}", (0, -THIGH, 0), rx(pose[f"knee_{s}"]["flexion"]))
        a = pose[f"ankle_{s}"]
        child(f"knee_{s}", f"ankle_{s}", (0, -SHANK, 0),
              chain(rx(-a["flexion"]), rz(-k * a["inversion"])))
        child(f"ankle_{s}", f"toes_{s}", (0, -ANKLE_HEIGHT, BALL_Z),
              rx(-pose[f"toes_{s}"]["flexion"]))
    return out
