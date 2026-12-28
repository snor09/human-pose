"""Solids. Every volume, body part or prop, is a loft: a stack of rings.

One representation gives the outline (hulls of the projected rings), the exact
depth under any pixel (for ordering) and surface points for drawn details.
"""
from math import copysign, cos, pi, sin

from .vec import add, apply, cross, dot, mul, sub, unit

N = 28          # points around a ring
BOX = 99        # squareness of a true rectangle, corners included
SMOOTH = 3      # rings inserted by smoothing, per authored ring


def _smooth(rings):
    """Monotone cubic interpolation along the axis: no corners, no overshoot."""
    n = len(rings)
    steps = [rings[i + 1][0] - rings[i][0] for i in range(n - 1)]
    columns = []
    for col in list(zip(*rings))[1:]:
        d = [(col[i + 1] - col[i]) / steps[i] for i in range(n - 1)]
        m = [d[0]] + [2 * p * q / (p + q) if p * q > 0 else 0.0
                      for p, q in zip(d, d[1:])] + [d[-1]]
        columns.append((col, m))
    out = []
    for i in range(n - 1):
        for k in range(SMOOTH):
            f, h = k / SMOOTH, steps[i]
            row = [rings[i][0] + f * h]
            for col, m in columns:
                row.append((1 + 2 * f) * (1 - f) ** 2 * col[i] + f * (1 - f) ** 2 * h * m[i]
                           + f * f * (3 - 2 * f) * col[i + 1] + f * f * (f - 1) * h * m[i + 1])
            out.append(tuple(row))
    return out + [rings[-1]]


class Solid:
    def __init__(self, name, frame, rings, axis="y", fill="skin", details=(), weld=None, smooth=True,
                 tube=False, skin=None, line=1.0, layers=(), volume=True, after=()):
        """rings: (t, centre_a, centre_b, radius_a, radius_b[, squareness]).

        axis 'y': a = X, b = Z.   axis 'z': a = X, b = Y.
        squareness 2 is an ellipse, higher values approach a rectangle.
        tube: the outline follows every ring, so it may curve inwards (a waist);
        otherwise the solid is convex and its outline is one hull.
        layers: clothing painted straight after this solid: [(solids, opening), ...].
        opening is None, or (point, direction, wanted): paint only when "that
        direction faces the camera" is equal to wanted.
        skin: optional function placing a local point in the world (bending parts).
        """
        self.name, self.fill = name, fill
        self.weld = weld            # solids sharing a weld key are drawn without seams
        self.pos, self.rot = frame or (None, None)
        self.skin, self.line, self.layers = skin, line, list(layers)
        self.volume = volume        # False: only colour on another solid
        self.after = after          # names of the solids that carry these details, when it has no shape itself
        rings = [r if len(r) > 5 else (*r, 2.0) for r in rings]
        step = SMOOTH if smooth else 1
        self.rings, self.axis = _smooth(rings) if smooth else rings, axis
        self.grid = [[self.world(i, 2 * pi * j / N) for j in range(N)]
                     for i in range(len(self.rings))]
        self.points = [p for ring in self.grid for p in ring]
        # index ranges of points: fine ones for the outline, coarse ones for ordering
        total = len(self.points)
        # neighbouring slices overlap by one band, which leaves no hairline between them
        self.slices = ([(i, min(i + 4 * N, total)) for i in range(0, total - 2 * N, 2 * N)]
                       if tube else [(0, total)])
        jump = 9 * N
        self.chunks = ([(i, min(i + jump + N, total)) for i in range(0, total - N, jump)]
                       if tube else self.slices)
        self.faces = []
        up = step * N               # the depth mesh is coarser than the outline
        for i in range(len(rings) - 1):
            for j in range(0, N, 2):
                a, b = i * up + j, i * up + (j + 2) % N
                self.faces += [(a, b, a + up), (b, b + up, a + up)]
        last = (len(rings) - 1) * up
        for j in range(1, N - 1):
            self.faces += [(0, j, j + 1), (last, last + j, last + j + 1)]
        # a detail is (colour, relative width, [(ring position, angle in radians), ...])
        self.details = [(colour, width, [self.surface(t * step, ang) for t, ang in line])
                        for colour, width, line in details]

    def _local(self, ring, ang):
        t, ca, cb, ra, rb, p = ring
        c, s = cos(ang), sin(ang)
        if p == BOX:
            if round(ang * N / (2 * pi)) in (4, 10, 18, 24):     # the points nearest to the corners
                c, s = copysign(1, c), copysign(1, s)
            k = max(abs(c), abs(s))
            return (ca + ra * c / k, t, cb + rb * s / k) if self.axis == "y" else (ca + ra * c / k, cb + rb * s / k, t)
        a = ca + ra * copysign(abs(c) ** (2 / p), c)
        b = cb + rb * copysign(abs(s) ** (2 / p), s)
        return (a, t, b) if self.axis == "y" else (a, b, t)

    def _place(self, p):
        return self.skin(p) if self.skin else add(self.pos, apply(self.rot, p))

    def world(self, i, ang):
        return self._place(self._local(self.rings[i], ang))

    def surface(self, t, ang):
        """World point and outward normal at fractional ring position t."""
        i = min(int(t), len(self.rings) - 2)
        f = t - i
        ring = tuple(a + (b - a) * f for a, b in zip(self.rings[i], self.rings[i + 1]))
        p = self._local(ring, ang)
        c = (ring[1], ring[0], ring[2]) if self.axis == "y" else (ring[1], ring[2], ring[0])
        here = self._place(p)
        out = sub(here, self._place(c))
        step = .05 if i + f < len(self.rings) - 1.1 else -.05
        ring = tuple(a + (b - a) * (f + step) for a, b in zip(self.rings[i], self.rings[i + 1]))
        normal = unit(cross(sub(self._place(self._local(ring, ang)), here),
                            sub(self._place(self._local(tuple(a + (b - a) * f for a, b in zip(
                                self.rings[i], self.rings[i + 1])), ang + .05)), here)))
        return here, normal if dot(normal, out) >= 0 else mul(normal, -1)


def limb(name, frame, profile, caps=(1.0, 1.0), **kw):
    """Limb along -Y. profile: (distance, radius x, radius z, z shift[, x shift]).

    caps: how far each end bulges, 1 is a hemisphere and 0 is cut flat.
    """
    profile = [(*p, 0.0)[:5] for p in profile]
    (d0, a0, b0, z0, x0), (d1, a1, b1, z1, x1) = profile[0], profile[-1]
    bend = (0.4, 0.8, 1.2, 1.5)
    rings = [(-d, x, z, a, b) for d, a, b, z, x in profile]
    if caps[0]:
        rings = [(-(d0 - caps[0] * a0 * sin(t)), x0, z0, a0 * cos(t), b0 * cos(t))
                 for t in reversed(bend)] + rings
    if caps[1]:
        rings += [(-(d1 + caps[1] * a1 * sin(t)), x1, z1, a1 * cos(t), b1 * cos(t)) for t in bend]
    return Solid(name, frame, rings, **{"tube": True, **kw})


def cut(profile, start, end):
    """The stretch of a limb profile between two distances."""
    def at(d):
        for p, q in zip(profile, profile[1:]):
            if p[0] <= d <= q[0]:
                f = (d - p[0]) / (q[0] - p[0])
                return tuple(a + (b - a) * f for a, b in zip(p, q))
        return profile[-1]
    return [at(start), *(p for p in profile if start < p[0] < end), at(end)]
