"""Checks: tell the author what is wrong with a pose. They never change it."""
from math import hypot

from .draw import VIEWS, Camera, hull
from .vec import add, apply, cross, dot, length, mul, sub

# Average ranges of the American Academy of Orthopaedic Surgeons, as listed by Norkin & White.
# Wrist extension is 70 there; 80 + TOLERANCE lets a hand carry weight, as in a push-up.
# The knee is 135 there, measured lying down; body weight folds it to about 150 when sitting on the heels.
# shortcut: shoulder rotation is not checked, its angles lose their meaning on a raised arm
LIMITS = {
    "spine": {"flexion": (-25, 80), "side": (-35, 35), "twist": (-45, 45)},
    "neck": {"flexion": (-45, 45), "side": (-45, 45), "twist": (-60, 60)},
    "elbow": {"flexion": (0, 150), "pronation": (-80, 80)},
    "wrist": {"flexion": (-80, 80), "deviation": (-30, 20)},
    "hip": {"flexion": (-20, 120), "abduction": (-20, 40), "rotation": (-45, 45)},
    "knee": {"flexion": (0, 150)},
    "ankle": {"flexion": (-50, 20), "inversion": (-15, 35)},
    "toes": {"flexion": (-45, 70)},
}
TOLERANCE = 10                  # people differ, and a load pushes a joint further
HINGES = ("knee", "elbow")      # these do not bend backwards: no tolerance at the lower end
MISSED = .01                    # metres
# D. A. Winter, segment mass / body mass and centre of mass from the first joint
MASSES = (("upper_arm", "shoulder", "elbow", .028, .436), ("forearm", "elbow", "wrist", .016, .430),
          ("thigh", "hip", "knee", .100, .433), ("shank", "knee", "ankle", .0465, .433))


def _name(part):
    if part[-2:] in ("_l", "_r"):
        part = {"l": "left ", "r": "right "}[part[-1]] + part[:-2]
    return part.replace("_", " ")


def limits(pose, joints):
    out = []
    for joint, angles in pose.items():
        table = LIMITS.get(joint if joint in LIMITS else joint[:-2], {})
        for angle, (low, high) in table.items():
            value = angles[angle]
            if joint.startswith("hip") and angle == "flexion":   # tight hamstrings with a straight knee
                high = min(high, 90 + .5 * max(0, pose[f"knee_{joint[-1]}"]["flexion"]))
            down = 1 if joint[:-2] in HINGES and angle == "flexion" else TOLERANCE
            if not low - down <= value <= high + TOLERANCE:
                out.append(f"{_name(joint)} {angle} is {value:.0f}, people reach about {low} to {high:.0f}")
    for s, k in (("l", 1), ("r", -1)):
        arm = sub(joints[f"elbow_{s}"][0], joints[f"shoulder_{s}"][0])
        x, _, z = mul([dot(arm, axis) for axis in zip(*joints["thorax"][1])], 1 / length(arm))
        if z < -.94:                             # 60 + TOLERANCE degrees behind the trunk
            out.append(f"{_name('arm_' + s)} is raised too far behind the back")
        elif x * k < -.87 or (x * k < -.5 and z < 0):
            out.append(f"{_name('arm_' + s)} crosses the body further than a shoulder allows")
    return out


def _inside(p, solid):
    """Is the point inside the solid? Looks only at the nearest ring."""
    best = None
    for ring in solid.grid:
        n = len(ring)
        c = mul(add(ring[0], ring[n // 2]), .5)
        u, v, d = sub(ring[0], c), sub(ring[n // 4], c), sub(p, c)
        normal = cross(u, v)
        size = length(normal)
        if size > 1e-9:
            off = abs(dot(d, normal)) / size
            if best is None or off < best[0]:
                best = (off, hypot(dot(d, u) / dot(u, u), dot(d, v) / dot(v, v)))
    return best is not None and best[0] < .015 and best[1] < 1


def _owner(name):
    """Solid name -> body part, e.g. hand_l.palm -> hand_l, glute_l -> trunk."""
    name = name.split(".")[0]
    return name if name[:-2] in ("hand", "forearm", "upper_arm", "foot", "shank", "thigh") else (
        "head" if name in ("head", "nose") else "trunk")


def overlaps(solids):
    """Limbs whose centre line runs inside another part."""
    solids = [s for s in solids if s.volume and hasattr(s, "grid")]
    boxes = [tuple(f(p[i] for p in s.points) for f in (min, max) for i in range(3)) for s in solids]
    beside = [{"hand", "forearm"}, {"forearm", "upper_arm"}, {"shank", "thigh"}, {"foot", "shank"},
              {"thigh", "trunk"}]
    found = {}
    for s in solids:
        a = _owner(s.name)
        if a in ("trunk", "head") or a[:-2] == "upper_arm":
            continue
        line = [mul(add(r[0], r[len(r) // 2]), .5) for r in s.grid[2:-2]]
        for other, box in zip(solids, boxes):
            b = _owner(other.name)
            joined = {a[:-2], b if b == "trunk" else b[:-2]}
            on_heels = a[:-2] in ("shank", "foot") and other.name.startswith("glute")
            if a == b or on_heels or (joined in beside and (b == "trunk" or a[-1] == b[-1])):
                continue
            if frozenset((a, b)) not in found and any(
                    all(box[i] < p[i] < box[i + 3] for i in range(3)) and _inside(p, other) for p in line):
                found[frozenset((a, b))] = f"{_name(a)} goes through the {_name(b)}"
    return list(found.values())


def through_furniture(solids, blocks):
    """Body parts whose centre line runs inside a piece of furniture."""
    found = {}
    for block in blocks:
        (bottom, _, _, w, d, _), top = block.rings[0], block.rings[-1][0]
        axes = tuple(zip(*block.rot))
        for s in solids:
            if s.volume and hasattr(s, "grid") and (_owner(s.name), block.name) not in found:
                for ring in s.grid[2:-2]:
                    p = sub(mul(add(ring[0], ring[len(ring) // 2]), .5), block.pos)
                    x, y, z = (dot(a, p) for a in axes)
                    if abs(x) < w and abs(z) < d and bottom < y < top:
                        found[_owner(s.name), block.name] = f"{_name(_owner(s.name))} goes through the {block.name}"
                        break
    return list(found.values())


def mass_centre(joints):
    total, centre = 0.0, (0.0, 0.0, 0.0)

    def put(mass, point):
        nonlocal total, centre
        total, centre = total + mass, add(centre, mul(point, mass))

    def mid(a, b, f=.5):
        return add(mul(a, 1 - f), mul(b, f))
    pos = {j: p for j, (p, _) in joints.items()}
    put(.081, pos["head"])
    put(.497, mid(mid(pos["hip_l"], pos["hip_r"]), mid(pos["shoulder_l"], pos["shoulder_r"])))
    for s in "lr":
        for _, a, b, mass, f in MASSES:
            put(mass, mid(pos[f"{a}_{s}"], pos[f"{b}_{s}"], f))
        put(.006, pos[f"wrist_{s}"])
        put(.0145, mid(pos[f"ankle_{s}"], pos[f"toes_{s}"]))
    return mul(centre, 1 / total)


def balance(joints, solids, height, tops=(0,)):
    """The weight must fall between the parts that touch the floor or another support (height: tops)."""
    # shortcut: the load in the hands is not counted, add it to mass_centre when heavy lifts matter
    base = hull([(p[0], p[2]) for s in solids for p in s.points
                 if p[1] < .015 * height or any(abs(p[1] - t) < .015 * height for t in tops)])
    x, _, z = mass_centre(joints)
    if len(base) < 3:
        return ["nothing rests on the floor"]
    # hull() is counter-clockwise: positive is inside
    gap = min(((bx - ax) * (z - az) - (bz - az) * (x - ax)) / hypot(bx - ax, bz - az)
              for (ax, az), (bx, bz) in zip(base, base[1:] + base[:1]))
    if gap >= 0:
        return []
    return [f"the weight falls {-gap * 100:.0f} cm outside the base of support "
            "(set \"balance\": false for a moving or supported figure)"]


def hidden_hands(pose, joints, views):
    """Hands that point at the viewer cannot be read."""
    out = []
    for view in views:
        back = Camera(*VIEWS[view]).back
        for s in "lr":
            way = apply(joints[f"wrist_{s}"][1], (0, -1, 0))
            if pose[f"hand_{s}"] in ("open", "point") and abs(dot(way, back)) > .9:
                out.append(f"{_name('hand_' + s)} points at the viewer in view '{view}': "
                           "use another view or turn the arm")
    return out


def check(pose, joints, solids, height, missed=None, views=(), steady=True,
          blocks=(), tops=(0,)):
    """Every problem found, in plain words."""
    out = limits(pose, joints)
    out += [f"{_name(name)} misses its contact by {gap * 100:.0f} cm: out of reach"
            for name, gap in (missed or {}).items() if gap > MISSED]
    sunk = {}
    for s in solids:
        low = min(p[1] for p in s.points)
        if low < -.012 * height:
            part = _owner(s.name)
            sunk[part] = min(low, sunk.get(part, 0))
    out += [f"{_name(part)} is {-low * 100:.0f} cm under the floor" for part, low in sunk.items()]
    out += overlaps(solids) + through_furniture(solids, blocks)
    if steady:
        out += balance(joints, solids, height, tops)
    return out + hidden_hands(pose, joints, views)
