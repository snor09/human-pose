"""The figure: body volumes hung on the solved skeleton."""
from math import cos, pi, radians, sin

from . import hair
from .skeleton import (ANKLE_HEIGHT, BALL_Z, BODIES, FOREARM, HIP_HEIGHT, LUMBAR_Y, PALM, SHANK, THIGH,
                       THORAX_Y, UPPER_ARM)
from .solids import Solid, cut, limb
from .vec import add, apply, chain, cross, dot, length, mul, rx, ry, rz, sub, unit

FRONT, BACK = pi / 2, -pi / 2
HEM = .55              # line weight where one colour of clothing ends
HAND_SCALE = 1.15      # hands are drawn slightly large so that they stay readable

# bend at each of the three finger joints, then thumb: (spread, curl towards palm)
HANDS = {
    "open": ((0, 3, 3), (48, 5)),
    "relaxed": ((14, 20, 14), (24, 14)),
    "grip": ((58, 74, 52), (12, 62)),
    "fist": ((80, 98, 62), (4, 66)),
    "point": ((80, 98, 62), (8, 62)),
}


def _hand(H, frame, side, shape, scale):
    """Local axes at rest: fingers -Y, thumb +Z, palm facing the body."""
    H *= HAND_SCALE * scale
    k = 1 if side == "l" else -1
    bends, (spread, curl) = HANDS[shape]
    name, fill = f"hand_{side}", "skin"

    # nearly straight fingers merge with the palm into one mitten; bent ones keep creases
    flat = max(bends) < 30

    def slab(label, fr, z, half_width, len_, thick, tip=False, start=0.004, weld=None):
        t = thick * H
        rings = [(start * H, 0, z * H, t * .75, half_width * H * .86, 3),
                 (-0.006 * H, 0, z * H, t, half_width * H, 3.4),
                 (-(len_ - 0.008) * H, 0, z * H, t * .94, half_width * H * .97, 3.4)]
        rings.append((-len_ * H, 0, z * H, t * .6, half_width * H * (.72 if tip else .9), 2.6))
        if weld:                                 # plain sleeves, rounded only at the fingertip
            wide = (0, z * H, t, half_width * H, 3)
            rings = [(.003 * H, *wide)] + (rings[2:] if tip else [(-(len_ + .001) * H, *wide)])
        return Solid(f"{name}.{label}", fr, rings, fill=fill, weld=weld)

    parts = [Solid(f"{name}.palm", frame, [
        (0.012 * H, 0, 0, .008 * H, .011 * H, 2.4),
        (-0.012 * H, 0, .001 * H, .0115 * H, .0185 * H, 2.8),
        (-0.034 * H, 0, 0, .0115 * H, .0235 * H, 3),
        (-PALM * H, 0, 0, .0095 * H, .0235 * H, 3),
        (-(PALM + .004) * H, 0, 0, .007 * H, .021 * H, 3)],
        fill=fill, weld=f"{name}.mitt" if flat else None)]

    def finger(label, z, half_width, angles, thick=.0082, weld=None):
        pos, rot = add(frame[0], apply(frame[1], (0, -PALM * H, 0))), frame[1]
        for i, (bend, len_) in enumerate(zip(angles, (.025, .017, .013))):
            rot = chain(rot, rz(-k * bend))
            parts.append(slab(f"{label}{i}", (pos, rot), z, half_width, len_, thick,
                              tip=i == 2, weld=weld))
            pos = add(pos, apply(rot, (0, -len_ * H, 0)))

    if shape == "point":
        finger("index", .0165, .0062, (0, 3, 3), .007, f"{name}.index")
        finger("fingers", -.0065, .0165, bends)
    else:
        finger("fingers", 0, .0225, bends, weld=f"{name}.mitt" if flat else None)

    # the thumb leaves the PALM (thenar mass), not the wrist
    base = add(frame[0], apply(frame[1], (-k * .003 * H, -.016 * H, .013 * H)))
    rot = chain(frame[1], ry(k * curl), rx(-spread))
    parts.append(limb(f"{name}.thumb0", (base, rot),
                      [(0, .0105 * H, .0105 * H, 0), (.024 * H, .0076 * H, .0076 * H, 0)], fill=fill, weld=f"{name}.thumb"))
    tip = add(base, apply(rot, (0, -.026 * H, 0)))
    parts.append(limb(f"{name}.thumb1", (tip, chain(rot, rx(spread * .45), rz(-k * curl * .5))),
                      [(0, .0074 * H, .0074 * H, 0), (.018 * H, .0058 * H, .0058 * H, 0)], fill=fill, weld=f"{name}.thumb"))
    return parts


def _foot(H, joints, side, scale, toes):
    """A plain shoe: rounded heel, instep, big toe on the inside, bending at the ball of the foot."""
    k = 1 if side == "l" else -1
    name, fill = f"foot_{side}", f"limb_{side}"

    def ring(z, half, top, centre=0.0, floor=0.0, sq=2.8):
        """floor and top are heights above the sole."""
        mid, r = (top + floor) / 2, (top - floor) / 2
        return (z * H, k * centre * H, mid * H, half * scale * H, r * H, sq)

    rows = [(-.0325, .0080, .022, 0, .007), (-.0300, .0135, .032, 0, .002),
            (-.0220, .0180, .042, 0, 0), (-.0080, .0196, .050, 0, 0), (.0100, .0204, .049, 0, 0),
            (.0300, .0217, .039, 0, 0), (.0520, .0234, .029, 0, 0),
            (BALL_Z, .0245, .0225, 0, 0),
            (BALL_Z + .020, .0226, .0185, -.0010, 0), (BALL_Z + .032, .0180, .0160, -.0030, .001),
            (BALL_Z + .039, .0112, .0120, -.0045, .003), (BALL_Z + .042, .0050, .0085, -.0050, .005)]
    ball = 7                                     # index of the widest row

    ankle_pos, ankle_rot = joints[f"ankle_{side}"]
    ground = add(ankle_pos, apply(ankle_rot, (0, -ANKLE_HEIGHT * H, 0)))
    start, bow = (BALL_Z - .020) * H, .036 * H   # the stretch of sole that curves

    def flex(p):
        x, y, z = p
        along = z - start
        if along > 0 and abs(toes) > .5:
            angle = radians(toes) * min(1.0, along / bow)
            r, rest = bow / radians(toes), max(0.0, along - bow)
            z = start + r * sin(angle) + rest * cos(angle) - y * sin(angle)
            y = r * (1 - cos(angle)) + rest * sin(angle) + y * cos(angle)
        return add(ground, apply(ankle_rot, (x, y, z)))

    def part(rows_, colour, **kw):
        return Solid(name, (ground, ankle_rot), [ring(*r) for r in rows_], axis="z", fill=colour,
                     weld=name, tube=True, skin=flex, **kw)

    def under(rows_, bend):
        """The sole seen from below, painted only when that stretch faces the camera."""
        down = apply(ankle_rot, apply(rx(-bend), (0, -1, 0)))
        middle = flex((0, 0, rows_[len(rows_) // 2][0] * H))
        return [part(rows_, "sole", line=.8)], (add(middle, mul(down, .001)), down, True)

    sole = [(z, w + .0008, min(.0075, top), c, 0) for z, w, top, c, _ in rows]
    upper = [(z, w, max(top, .0085), c, .005) for z, w, top, c, _ in rows]
    laces = [("sole", .9, [(t, FRONT + d) for d in (-.5, -.25, 0, .25, .5)]) for t in (4.7, 5.3, 5.9)]
    return [part(sole, "sole", line=.8, layers=[
        ([part(upper, fill, details=laces)], None),
        under(sole[:ball + 1], 0), under(sole[ball:], toes)])]


# Girths measured on the CC0 MakeHuman body with tools/measure_makehuman.py, then smoothed
# where the arms and thighs merge with the trunk.
# One continuous trunk, crotch to neck, at standing heights:
# (height, z shift, half width, half depth, squareness)
MALE_TRUNK = [
    (0.460, -0.0020, 0.0140, 0.0200, 2.0), (0.470, -0.0030, 0.0400, 0.0380, 2.1), (0.490, -0.0030, 0.0750, 0.0500, 2.3),
    (0.515, 0.0010, 0.0945, 0.0580, 2.4), (0.540, 0.0050, 0.0925, 0.0611, 2.4), (0.570, 0.0124, 0.0885, 0.0592, 2.4),
    (0.600, 0.0183, 0.0833, 0.0541, 2.3), (0.630, 0.0170, 0.0790, 0.0528, 2.3), (0.665, 0.0135, 0.0785, 0.0572, 2.3),
    (0.700, 0.0113, 0.0845, 0.0613, 2.4), (0.735, 0.0113, 0.0965, 0.0645, 2.5), (0.765, 0.0076, 0.1040, 0.0640, 2.5),
    (0.788, 0.0030, 0.1080, 0.0580, 2.3), (0.806, -0.0005, 0.1110, 0.0490, 2.2), (0.820, -0.0020, 0.1060, 0.0420, 2.1),
    (0.832, -0.0010, 0.0860, 0.0370, 2.0), (0.843, 0.0015, 0.0620, 0.0345, 2.0), (0.854, 0.0040, 0.0450, 0.0335, 2.0),
    (0.864, 0.0060, 0.0355, 0.0315, 2.0), (0.872, 0.0075, 0.0290, 0.0270, 2.0),]
FEMALE_TRUNK = [
    (0.460, -0.0020, 0.0140, 0.0220, 2.0), (0.470, -0.0040, 0.0420, 0.0420, 2.1), (0.490, -0.0080, 0.0750, 0.0550, 2.3),
    (0.515, -0.0080, 0.0905, 0.0600, 2.4), (0.540, -0.0037, 0.0900, 0.0610, 2.4), (0.570, 0.0075, 0.0850, 0.0575, 2.3),
    (0.600, 0.0155, 0.0765, 0.0519, 2.2), (0.632, 0.0180, 0.0695, 0.0494, 2.2), (0.665, 0.0180, 0.0705, 0.0519, 2.2),
    (0.700, 0.0085, 0.0765, 0.0500, 2.2), (0.735, 0.0045, 0.0850, 0.0530, 2.3), (0.760, -0.0005, 0.0915, 0.0530, 2.3),
    (0.786, -0.0030, 0.0965, 0.0545, 2.2), (0.806, -0.0070, 0.0990, 0.0460, 2.2), (0.820, -0.0090, 0.0940, 0.0390, 2.1),
    (0.832, -0.0080, 0.0750, 0.0335, 2.0), (0.843, -0.0055, 0.0520, 0.0300, 2.0), (0.854, -0.0030, 0.0355, 0.0290, 2.0),
    (0.864, -0.0015, 0.0285, 0.0265, 2.0), (0.872, 0.0000, 0.0230, 0.0220, 2.0),]

# Limbs: (fraction of the length, half width, half depth, z shift, outward shift)
MALE_LIMBS = {
    "upper_arm": [(0, .0275, .0300, 0, 0), (.10, .0300, .0320, 0, 0), (.24, .0300, .0315, -.001, 0),
                  (.42, .0270, .0284, 0, 0), (.60, .0253, .0281, .001, 0), (.82, .0225, .0245, .001, 0),
                  (1, .0205, .0225, 0, 0)],
    "forearm": [(0, .0208, .0225, 0, 0), (.18, .0233, .0230, .001, 0), (.35, .0220, .0210, .001, 0),
                (.55, .0178, .0180, 0, 0), (.75, .0138, .0155, 0, 0), (.98, .0119, .0145, 0, 0)],
    "thigh": [(0, .0440, .0500, .003, -.003), (.12, .0475, .0520, .008, -.005),
              (.30, .0499, .0495, .014, -.006), (.50, .0458, .0486, .013, -.005),
              (.72, .0370, .0415, .008, -.003), (.90, .0312, .0350, .002, -.001), (1, .0298, .0335, 0, 0)],
    "shank": [(0, .0298, .0335, 0, 0), (.12, .0285, .0335, -.006, .002), (.34, .0322, .0333, -.012, .004),
              (.50, .0289, .0285, -.010, .004), (.70, .0196, .0225, -.006, .003),
              (.86, .0150, .0205, -.003, .001), (.97, .0155, .0205, -.001, 0)],
}
FEMALE_LIMBS = {
    "upper_arm": [(0, .0235, .0265, 0, 0), (.10, .0258, .0280, 0, 0), (.24, .0260, .0278, 0, 0),
                  (.42, .0245, .0260, 0, 0), (.60, .0224, .0255, 0, 0), (.82, .0207, .0230, 0, 0),
                  (1, .0190, .0210, 0, 0)],
    "forearm": [(0, .0190, .0210, 0, 0), (.18, .0212, .0205, 0, 0), (.35, .0205, .0190, 0, 0),
                (.55, .0175, .0166, 0, 0), (.75, .0140, .0145, 0, 0), (.98, .0104, .0135, 0, 0)],
    "thigh": [(0, .0430, .0510, .001, -.001), (.12, .0455, .0525, .005, -.002),
              (.30, .0455, .0505, .010, -.003), (.50, .0420, .0505, .010, -.004),
              (.72, .0358, .0430, .007, -.003), (.90, .0312, .0350, .003, -.001), (1, .0300, .0328, .001, 0)],
    "shank": [(0, .0300, .0328, .001, 0), (.12, .0290, .0310, -.006, .002), (.34, .0315, .0332, -.012, .005),
              (.50, .0282, .0300, -.011, .004), (.70, .0198, .0232, -.006, .004),
              (.86, .0148, .0195, -.003, .002), (.97, .0145, .0190, -.001, 0)],
}

# neck, hands and feet are multipliers; clothing ends are fractions of the limb;
# seat is (z shift, size) of the gluteal volume
LOOKS = {
    "male": {"trunk": MALE_TRUNK, "limbs": MALE_LIMBS, "neck": 1.24, "hand": 1, "foot": 1.05, "jaw": 1,
             "seat": (.012, .90), "bust": False, "sleeve": .50, "shorts": .535, "shirt": "shirt", "hair": "short"},
    "female": {"trunk": FEMALE_TRUNK, "limbs": FEMALE_LIMBS, "neck": 1.0, "hand": .92, "foot": .97,
               "jaw": .93, "seat": (.007, .90), "bust": True, "sleeve": .32, "shorts": .42, "shirt": "shirt_f", "hair": "bob"},
}

# joints where two parts grow into each other: no contour is drawn across them
# (part, part, joint, radius as a fraction of height, material on both sides)
SEAMS = [("trunk", "head", "head", .045, "skin")]      # nape
for _s in "lr":
    SEAMS += [(f"forearm_{_s}", f"upper_arm_{_s}", f"elbow_{_s}", .030, "skin"),
              (f"hand_{_s}.palm", f"forearm_{_s}", f"wrist_{_s}", .020, "skin"),
              (f"thigh_{_s}", "trunk", f"hip_{_s}", .110, "shorts"),
              (f"shank_{_s}", f"thigh_{_s}", f"knee_{_s}", .042, "skin")]


def seams_for(joints, height):
    """The seams of a posed figure: (part, part, world point, radius, material)."""
    out = [(a, b, joints[j][0], r * height, c) for a, b, j, r, c in SEAMS]
    down = apply(joints["thorax"][1], (0, -1, 0))
    for s in "lr":
        pos, rot = joints[f"shoulder_{s}"]
        lifted = (1 - dot(down, apply(rot, (0, -1, 0)))) / 2          # 0 hanging, 1 overhead
        for shirt in ("shirt", "shirt_f"):
            out.append((f"upper_arm_{s}", "trunk", pos, (.048 + .045 * lifted) * height, shirt))
    return out


def _between(a, b, front):
    """Frame at a whose -Y axis points to b."""
    y = unit(sub(a, b))
    x = unit(cross(y, front))
    return a, tuple(zip(x, y, cross(x, y)))


def _egg(low, high, a, b, z_low, z_mid, z_high, y=0.0, x=0.0, n=12):
    """Rings of an egg on the Y axis: `low` below its widest ring, `high` above."""
    rings = []
    for i in range(n + 1):
        t = pi * (.03 + .94 * i / n)
        h, w = -cos(t), sin(t)
        z = z_mid + (z_low - z_mid if h < 0 else z_high - z_mid) * h * h
        rings.append((y + h * (low if h < 0 else high), x, z, a * w, b * w))
    return rings


def _hip_bend(pose, side):
    """0 with a straight hip, 1 in a deep squat."""
    return max(0.0, min(1.0, pose[f"hip_{side}"]["flexion"] / 110))


def _trunk_skin(joints, pose, H):
    """Blend the spine joints along the height, so that the trunk bends like flesh."""
    bends = _hip_bend(pose, "l"), _hip_bend(pose, "r")
    bones = [(joints["pelvis"], HIP_HEIGHT * H), (joints["lumbar"], LUMBAR_Y * H),
             (joints["thorax"], THORAX_Y * H)]

    def ease(y, lo, hi):
        f = max(0.0, min(1.0, (y / H - lo) / (hi - lo)))
        return f * f * (3 - 2 * f)

    def place(p):
        # a flexed thigh takes the underside of the pelvis up with it, behind the glutes
        left = max(0.0, min(1.0, .5 + p[0] / (.08 * H)))
        bend = bends[0] * left + bends[1] * (1 - left)
        if bend:
            tuck = 1 - .12 * bend * (1 - ease(p[1], .500, .600)) if p[2] < 0 else 1
            p = (p[0], p[1] + .62 * max(0.0, .525 * H - p[1]) * bend, p[2] * tuck)
        up, top = ease(p[1], .525, .615), ease(p[1], .595, .700)
        out = (0.0, 0.0, 0.0)
        for ((pos, rot), rest), w in zip(bones, ((1 - up), up * (1 - top), up * top)):
            if w:
                q = add(pos, apply(rot, (p[0], p[1] - rest, p[2])))
                out = add(out, mul(q, w))
        return out
    return place


def build(joints, pose, height=1.75, body="male"):
    H = height
    look = LOOKS[body]
    TRUNK = look["trunk"]
    j = joints

    def rings(rows, dy=0.0):
        return [((y + dy) * H, 0, cz * H, a * H, b * H, sq) for y, cz, a, b, sq in rows]

    def arc(t, start, end, bow, facing=FRONT):
        return [(t + bow * (1 - (n / 4 - 1) ** 2), facing + start + (end - start) * n / 8)
                for n in range(9)]

    skin = _trunk_skin(j, pose, H)

    def garment(name, low, high, fill, scoop=0.0, details=()):
        """A stretch of the trunk in another colour, as if painted on. scoop lowers the front of the collar."""
        rows = [r for r in TRUNK if low < r[0] < high]

        def at(y):
            p, q = next((p, q) for p, q in zip(TRUNK, TRUNK[1:]) if p[0] <= y <= q[0])
            return tuple(a + (b - a) * (y - p[0]) / (q[0] - p[0]) for a, b in zip(p, q))
        rows = [at(low), *rows, at(high)]

        def place(p):
            near_top = max(0.0, min(1.0, (p[1] / H - high + .03) / .03))
            return skin((p[0], p[1] - scoop * near_top * max(p[2], 0), p[2]))
        return Solid(name, None, rings(rows),
                     tube=True, skin=place, fill=fill, line=HEM, details=details, volume=False)

    glutes, seat = [], []
    for s, k in (("l", 1), ("r", -1)):
        # with the hip flexed the muscle turns with the thigh, stretches and flattens
        bend = _hip_bend(pose, s)
        turn = rx(-pose[f"hip_{s}"]["flexion"] * .20)
        pos, rot = j["pelvis"]
        frame = (add(pos, apply(rot, (k * BODIES[body]["hip"] * H, 0, 0))), chain(rot, turn))
        shift, size = look["seat"]
        size *= 1 - .10 * bend
        flat = 1 - .22 * bend
        # it also reaches further up the back, so that spine, buttock and thigh make one curve
        shape = _egg(.047 * size * H, (.068 + .022 * bend) * size * H, .041 * size * H, .044 * size * H,
                     *((z + shift) * flat * H for z in (-.029, -.034, -.012 - .004 * bend)),
                     y=(-.008 - .001 * bend) * H, x=-k * .006 * H)
        glutes.append(Solid(f"glute_{s}", frame, shape, weld="trunk"))
        seat.append(Solid(f"seat_{s}", frame, shape, fill="shorts", volume=False))
    flesh, cloth = [], []                        # extra volumes of the chest, and their shirt

    def under_shirt(name, frame, profile_or_rings, tube, details=()):
        for fill, kw, group in (("skin", {"weld": "trunk"}, flesh),
                                (look["shirt"], {"volume": False, "details": details}, cloth)):
            make = limb if tube else Solid
            group.append(make(f"{name}.{fill}", frame, profile_or_rings, fill=fill, **kw))

    def bridge(name, a, ra, b, rb):
        """A muscle belly between two world points."""
        under_shirt(name, _between(a, b, apply(j["thorax"][1], (0, 0, 1))),
                    [(0, ra * H, ra * H, 0), (length(sub(b, a)), rb * H, rb * H, 0)], True)

    girth = look["limbs"]["upper_arm"][2][1]
    for s, k in (("l", 1), ("r", -1)):
        pos, rot = j[f"shoulder_{s}"]
        inner = add(pos, apply(rot, (0, -.20 * UPPER_ARM * H, 0)))
        side = look["trunk"][10][2]
        bridge(f"lat_{s}", skin((k * (side - .031) * H, .735 * H, 0)), .030, inner, girth * .92)
        bridge(f"trap_{s}", skin((k * .030 * H, .838 * H, -.004 * H)), .014, pos, .019)
        if look["bust"]:
            chest_pos, chest_rot = j["thorax"]
            centre = add(chest_pos, apply(chest_rot, (k * .0400 * H, (.727 - THORAX_Y) * H, .046 * H)))
            under_shirt(f"bust_{s}", (centre, chest_rot),
                        _egg(.029 * H, .062 * H, .0370 * H, .0360 * H, -.002 * H, .001 * H, -.026 * H, y=-.006 * H),
                        False, details=[("detail", 1.1, [(1.7 + 4.6 * abs(n / 9) ** 2.2, FRONT - k * n * .15)
                                                         for n in range(-6, 10)])])
    shorts = garment("shorts", .4601, .606, "shorts", details=[
        ("ink", .8, [(t / 4, BACK) for t in range(3, 12)])])
    # shirt details, measured in rings from the hem
    muscles = [] if look["bust"] else [
        ("detail", .7, arc(4.8, .22, .95, -.25)), ("detail", .7, arc(4.8, -.22, -.95, -.25)),
        ("detail", .7, [(t / 4, FRONT) for t in range(4, 15)])]            # midline of chest and belly
    shirt = garment("shirt", .590, .846, look["shirt"], scoop=.5, details=muscles + [
        ("detail", .7, [(t / 2, BACK) for t in range(3, 14)])])
    n = look["neck"] * H
    throat = [(-.012 * H, .026 * n, .027 * n, .003 * H), (.034 * H, .027 * n, .027 * n, -.004 * H)]
    neck = limb("neck", j["head"], throat, weld="trunk")
    # the neck comes out of the collar, whose opening tilts forward
    chest_pos, chest_rot = j["thorax"]
    collar = (add(chest_pos, apply(chest_rot, (0, (.844 - THORAX_Y) * H, 0))),
              apply(chest_rot, (0, 1, .4)), True)
    hem = (j["lumbar"][0], apply(j["lumbar"][1], (0, -1, 0)), True)
    trunk = Solid("trunk", None, rings(TRUNK), tube=True, skin=skin, weld="trunk", layers=[
        ([shorts, *seat], None), ([shirt, *cloth], None),
        ([limb("throat", j["head"], cut(throat, -.012 * H, .020 * H), caps=(1, .5), volume=False)], collar),
        ([shorts, *seat], hem)])

    def across(t, start, end, lift=0.0):
        """A short stroke over the face, arched by `lift` rings."""
        return [(t + lift * (1 - (n / 3 - 1) ** 2), FRONT + start + (end - start) * n / 6)
                for n in range(7)]

    # smooth egg-shaped head; the nose is welded on, so it shows only in the outline
    w = look["jaw"]
    skull = [
        (-.008, .035, .012 * w, .010, 2.0), (.000, .029, .025 * w, .025, 2.1),
        (.014, .021, .034 * w, .037, 2.1), (.034, .012, .041 * w, .047, 2.1),
        (.060, .006, .0455, .055, 2.0), (.085, .002, .0455, .056, 2.0),
        (.108, -.001, .037, .046, 2.0), (.121, -.002, .025, .032, 2.0),
        (.128, -.002, .013, .017, 2.0), (.1305, -.002, .003, .004, 2.0)]
    painted, locks = hair.build(look["hair"], j["head"], H, skull)
    head = Solid("head", j["head"], rings(skull), weld="head",
        layers=[(painted, None)] if painted else [],
        details=[("ink", 1.4, across(3.9, .32, .52)), ("ink", 1.4, across(3.9, -.32, -.52)),
                 ("detail", .9, across(4.36, .22, .66, .11)), ("detail", .9, across(4.36, -.22, -.66, .11)),
                 ("detail", 1, across(2.1, -.27, .27))])
    nose = Solid("nose", j["head"], rings([
        (.030, .056, .004, .003, 2.0), (.034, .058, .0065, .0085, 2.0),
        (.044, .057, .0045, .006, 2.0), (.058, .056, .003, .003, 2.0)]), weld="head",
        details=[("detail", 1, across(.45, -.9, .9))])
    head_pos, head_rot = j["head"]
    parts = [trunk, neck, *glutes, *flesh, head, nose, *locks]
    for s, k in (("l", 1), ("r", -1)):
        if look["hair"] == "bob":                # the hair covers the ears
            break
        ear = add(head_pos, apply(head_rot, (k * .047 * H, .052 * H, -.002 * H)))
        parts.append(Solid(f"ear_{s}", (ear, head_rot), rings([
            (-.013, 0, .002, .003, 2), (-.007, 0, .005, .007, 2),
            (.006, 0, .006, .009, 2), (.013, 0, .003, .005, 2)]), line=.8))
    for s, k in (("l", 1), ("r", -1)):
        fill = f"limb_{s}"

        def bone(part, joint, length, wear=(), caps=(1, 1), details=()):
            """wear: (from, to, colour) in fractions of the length."""
            name, rows = f"{part}_{s}", look["limbs"][part]
            unit_ = length * H
            profile = [(t * unit_, a * H, b * H, z * H, k * x * H) for t, a, b, z, x in rows]

            def stretch(t0, t1, colour="skin", ends=(0, 0)):
                return [limb(name, j[joint], cut(profile, t0 * unit_, t1 * unit_),
                             caps=ends, fill=colour, line=HEM, volume=False)]

            # split the limb where the colour changes, then paint from the far end to the near one
            marks = sorted({0, rows[-1][0], *(t for w in wear for t in w[:2])})
            pieces = []
            for t0, t1 in zip(marks, marks[1:]):
                colour = next((c for lo, hi, c in wear if lo <= t0 and t1 <= hi), "skin")
                pieces.append(stretch(t0, t1, colour, ends=(caps[0] if t0 == 0 else 0,
                                                            caps[1] if t1 == marks[-1] else 0)))
            pos, rot = j[joint]
            worn = []
            tip = (add(pos, apply(rot, (0, -marks[len(marks) // 2] * unit_, 0))), apply(rot, (0, -1, 0)))
            if wear:
                worn = ([(p, (*tip, True)) for p in pieces]
                        + [(p, (*tip, False)) for p in reversed(pieces)])
            parts.append(limb(name, j[joint], profile, caps=caps, layers=worn, details=details))
        bone("upper_arm", f"shoulder_{s}", UPPER_ARM, caps=(.52, 1),
             wear=[(0, look["sleeve"], look["shirt"]), (look["sleeve"], look["sleeve"] + .06, fill)])
        bone("forearm", f"elbow_{s}", FOREARM, wear=[(.74, .87, fill)])
        bone("thigh", f"hip_{s}", THIGH, caps=(.45, 1),
             wear=[(0, look["shorts"], "shorts"), (look["shorts"], look["shorts"] + .045, fill)])
        bone("shank", f"knee_{s}", SHANK, caps=(1, .7),
             details=[("detail", .8, [(5.6 + n * .2, BACK) for n in range(8)])])          # calf split
        # the knee is only two soft creases on the skin, halfway between thigh and shank
        pos, rot = j[f"knee_{s}"]
        depth = sum(look["limbs"]["shank"][0][2:4])
        half = chain(rot, rx(-pose[f"knee_{s}"]["flexion"] / 2))
        parts.append(Solid(f"knee_mark_{s}", (pos, half), rings([
            (-.024, 0, .024, depth, 2), (0, 0, .027, depth, 2), (.016, 0, .027, depth, 2)]),
            volume=False, after=(f"thigh_{s}", f"shank_{s}"), details=[
                ("detail", .9, [(.12 + 1.05 * (n / 6) ** 1.4, FRONT + side * (.22 + .40 * sin(n / 6 * 1.7)))
                                for n in range(7)]) for side in (1, -1)]))
        parts += _hand(H, j[f"wrist_{s}"], s, pose[f"hand_{s}"], look["hand"])
        parts += _foot(H, j, s, look["foot"], pose[f"toes_{s}"]["flexion"])
    return parts
