"""Hair: an open shell fixed to the skull, so it needs no physics from any angle.

With no thickness it is hair painted on the head. With thickness, the inside and the
outside are two surfaces sorted by depth, the inside always under the head.
"""
from math import cos, degrees, pi, sin

from .solids import _smooth
from .vec import add, apply, sub, unit

AROUND, UP = 60, 9

# (height above the head joint, z shift, half width, half depth)
BOB = [(-.022, -.012, .041, .042), (-.010, -.009, .0475, .049), (.010, -.005, .0520, .057),
       (.040, -.002, .0535, .0625), (.070, .000, .0535, .0635), (.095, -.001, .0480, .0580),
       (.115, -.002, .0360, .0440), (.129, -.002, .0200, .0250), (.1345, -.002, .0002, .0002)]


def _blend(points, x):
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            f = (x - x0) / (x1 - x0)
            return y0 + (y1 - y0) * f * f * (3 - 2 * f)
    return points[-1][1]


def _short_line(turn):
    """Lower edge of short hair: rounded forehead, tapered sideburn, around the ear, nape."""
    side = abs(turn)
    fringe = .003 * max(0.0, 1 - side / 45) * (1 if turn > 0 else -1) * min(1.0, side / 15)
    return fringe + _blend([(0, .1055), (26, .103), (46, .092), (60, .074), (72, .053), (77, .053),
                            (87, .070), (101, .070), (116, .046), (138, .026), (180, .020)], side)


def _bob_line(turn):
    """Lower edge of the bob: a side-swept fringe, then down to the jaw and the nape."""
    if turn > 0:
        return _blend([(0, .106), (18, .110), (40, .090), (54, .040), (66, -.004), (120, -.014),
                       (180, -.018)], turn)
    return _blend([(0, .106), (30, .092), (46, .076), (58, .030), (70, -.004), (120, -.014),
                   (180, -.018)], -turn)


class Shell:
    """A surface made of quads. facing True shows its outside, False its inside."""

    def __init__(self, name, frame, H, rows, line, fill, facing, details=(), volume=True, around=AROUND):
        self.name, self.fill, self.facing, self.line = name, fill, facing, .9
        self.weld, self.layers, self.volume = None, [], volume
        fine = _smooth(rows)
        top = rows[-1][0]

        def place(ang, y):
            row = fine[-1]
            for p, q in zip(fine, fine[1:]):
                if p[0] <= y <= q[0]:
                    f = (y - p[0]) / (q[0] - p[0])
                    row = tuple(a + (b - a) * f for a, b in zip(p, q))
                    break
            _, cz, a, b = row
            local = (a * cos(ang) * H, y * H, (cz + b * sin(ang)) * H)
            return add(frame[0], apply(frame[1], local))

        def edge(ang):
            turn = (degrees(pi / 2 - ang) + 180) % 360 - 180
            return line(turn)
        self.points = []
        for i in range(around):
            ang = 2 * pi * i / around
            low = edge(ang)
            self.points += [place(ang, low + (top - low) * sin(pi / 2 * n / UP)) for n in range(UP + 1)]
        w = UP + 1
        self.quads = [(i * w + n, i * w + n + 1, ((i + 1) % around) * w + n + 1, ((i + 1) % around) * w + n)
                      for i in range(around) for n in range(UP)]
        middle = add(frame[0], apply(frame[1], (0, .06 * H, 0)))
        self.details = []
        for colour, weight, stroke in details:
            pts = [place(pi / 2 - turn * pi / 180, max(y, line(turn))) for turn, y in stroke]
            self.details.append((colour, weight, [(p, unit(sub(p, middle))) for p in pts]))


def build(style, frame, H, head_rows):
    """Returns (colour painted on the head, separate surfaces)."""
    if style == "none":
        return [], []
    if style == "short":
        rows = [(y, cz, a + .0008, b + .0008) for y, cz, a, b, _ in head_rows]
        rows.append((rows[-1][0] + .0006, rows[-1][1], .0002, .0002))
        # it leaves the scalp gradually, more at the front, so the edge still lies on the skin
        full = []
        for y, cz, a, b in rows:
            lift = .0060 * _blend([(.070, 0), (.118, 1)], max(.070, y))
            full.append((y + lift, cz + lift * .35, a + lift * .5, b + lift * .7))
        full.append((full[-1][0] + .0006, full[-1][1], .0002, .0002))      # close the crown
        comb = [("hair_line", .7, [(start - n * step, y + rise * n) for n in range(8)])
                for start, step, y, rise in ((36, -7, .108, .0016), (30, 7, .113, .0004), (24, 6, .120, .0003))]
        return [], [Shell("hair", frame, H, full, _short_line, "hair", True, comb, around=120)]
    strands = [("hair_line", .8, [(18 - n * 3, .129 - n * .0035) for n in range(7)]),
               ("hair_line", .8, [(-62 - n * 1.5, .110 - n * .013) for n in range(8)]),
               ("hair_line", .8, [(74 + n * 1.5, .110 - n * .013) for n in range(8)]),
               ("hair_line", .8, [(150, .110 - n * .013) for n in range(8)]),
               ("hair_line", .8, [(-150, .110 - n * .013) for n in range(8)])]
    return [], [Shell("hair.in", frame, H, BOB, _bob_line, "hair_in", False),
                Shell("hair", frame, H, BOB, _bob_line, "hair", True, strands)]
