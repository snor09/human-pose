"""Camera, depth ordering, and the SVG / PNG back ends."""
from math import cos, hypot, radians, sin
from xml.sax.saxutils import escape

from .vec import add, apply, dot, mul, sub

VIEWS = {  # name: (azimuth, elevation). Azimuth 90 looks at the figure's left side.
    "front": (0, 0), "back": (180, 0), "left": (90, 0), "right": (-90, 0),
    "three-quarter": (35, 12), "three-quarter-right": (-35, 12),
    "three-quarter-back": (145, 12), "top": (0, 89),
}
PALETTE = {
    "prop": "#cdd1d8", "prop_top": "#e6e8ec", "prop_side": "#bcc1ca", "metal": "#a4aab4", "plate": "#4a4f59",
    "paper": "#ffffff", "ink": "#2b2d33", "detail": "#8a8478", "floor": "#b9bcc4",
    "shadow": "#e7e8ec", "skin": "#efd9c5", "shirt": "#d5dde6", "shirt_f": "#cfe4de", "shorts": "#66707f", "sole": "#f7f7f5",
    "hair": "#5b4639", "hair_in": "#3f3029", "hair_line": "#3f3029",
    "limb_l": "#5fa0dc", "limb_r": "#f2954f",     # left and right accents: cuffs, bands, shoes
    "text": "#2b2d33", "muted": "#6d717b",
}


class Camera:
    def __init__(self, azimuth=0, elevation=0, target=(0, 0, 0), distance=None):
        """distance None is orthographic, otherwise metres from the target."""
        a, e = radians(azimuth), radians(elevation)
        self.back = (sin(a) * cos(e), sin(e), cos(a) * cos(e))   # target -> camera
        self.right = (cos(a), 0.0, -sin(a))
        self.up = (-sin(a) * sin(e), cos(e), -cos(a) * sin(e))
        self.target, self.distance, self.elevation = target, distance, elevation

    def project(self, p):
        """(x right, y up, depth towards the camera)."""
        d = sub(p, self.target)
        x, y, z = dot(d, self.right), dot(d, self.up), dot(d, self.back)
        if self.distance:
            k = self.distance / max(self.distance - z, 0.05)
            return x * k, y * k, z
        return x, y, z

    def faces(self, point, normal):
        if self.distance:
            eye = add(self.target, mul(self.back, self.distance))
            return dot(normal, sub(eye, point)) > 0
        return dot(normal, self.back) > 0.05


def hull(points):
    pts = sorted({(round(p[0], 6), round(p[1], 6)) for p in points})
    if len(pts) < 3:
        return pts

    def half(seq):
        out = []
        for p in seq:
            while len(out) > 1 and ((out[-1][0] - out[-2][0]) * (p[1] - out[-2][1])
                                    - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0])) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]
    return half(pts) + half(reversed(pts))


def _clip(a, b):
    """Intersection of two counter-clockwise convex polygons."""
    out = a
    for i, q in enumerate(b):
        p = b[i - 1]
        ex, ey = q[0] - p[0], q[1] - p[1]
        src, out = out, []
        for n, v in enumerate(src):
            u = src[n - 1]
            du = ex * (u[1] - p[1]) - ey * (u[0] - p[0])
            dv = ex * (v[1] - p[1]) - ey * (v[0] - p[0])
            if (du >= 0) != (dv >= 0):
                t = du / (du - dv)
                out.append((u[0] + (v[0] - u[0]) * t, u[1] + (v[1] - u[1]) * t))
            if dv >= 0:
                out.append(v)
        if len(out) < 3:
            return []
    return out


BANDS = 40


def _outline(solid, pts):
    """The convex polygons whose union is the solid as seen on screen."""
    if not hasattr(solid, "quads"):
        return [hull(pts[i:j]) for i, j in solid.slices]
    return [hull([pts[i] for i in quad]) for quad in _shown(solid, pts)]


def _shown(solid, pts):
    """The quads of a shell that turn the wanted side to the camera."""
    out = []
    for quad in solid.quads:
        q = [pts[i] for i in quad]
        area = ((q[2][0] - q[0][0]) * (q[3][1] - q[1][1]) - (q[2][1] - q[0][1]) * (q[3][0] - q[1][0]))
        if (area > 0) == solid.facing:
            out.append(quad)
    return out


def _faces(solid, pts):
    if not hasattr(solid, "quads"):
        return solid.faces
    return [t for a, b, c, d in _shown(solid, pts) for t in ((a, b, c), (a, c, d))]


def _chunks(solid, pts):
    if not hasattr(solid, "quads"):
        return [hull(pts[i:j]) for i, j in solid.chunks]
    seen = [pts[i] for quad in _shown(solid, pts) for i in quad]
    return [hull(seen)] if seen else []


class _Shape:
    """One item of the drawing order: a solid, or several welded together."""

    def __init__(self, solids, cam):
        self.solid = solids[0]
        self.name = self.solid.name
        # paint layers: the body first, then each garment over it
        layers = [solids]
        for s in solids:
            for i, (garment, opening) in enumerate(s.layers, 1):
                if len(layers) <= i:
                    layers.append([])
                if opening is None or cam.faces(*opening[:2]) == opening[2]:
                    layers[i] = layers[i] + garment
        layers = [layer for layer in layers if layer]
        solids = [s for layer in layers for s in layer]
        flat = {id(s): [cam.project(p) for p in s.points] for s in solids}
        # painted clothing has the shape of the body below it: depth needs the body only
        meshes = [(flat[id(s)], _faces(s, flat[id(s)])) for s in solids if s.volume]
        self.layers = [(layer[0].fill, layer[0].line,
                        [o for s in layer for o in _outline(s, flat[id(s)])],
                        [run for s in layer for run in self._visible(s, cam)])
                       for layer in layers]
        self.outlines = [o for _, _, outlines, _ in self.layers for o in outlines]
        self.chunks = [c for s in solids if s.volume for c in _chunks(s, flat[id(s)])]
        xs = [p[0] for o in self.outlines for p in o]
        ys = [p[1] for o in self.outlines for p in o]
        self.box = (min(xs), min(ys), max(xs), max(ys))
        depths = [p[2] for pts, _ in meshes for p in pts]
        self.depth = sum(depths) / len(depths)
        # triangles sorted into horizontal bands, so that a lookup reads only a few
        self.bands = [[] for _ in range(BANDS)]
        for pts, faces in meshes:
            for i, j, k in faces:
                tri = (*pts[i], *pts[j], *pts[k])
                lo, hi = self._band(min(tri[1], tri[4], tri[7])), self._band(max(tri[1], tri[4], tri[7]))
                for n in range(lo, hi + 1):
                    self.bands[n].append(tri)
    @staticmethod
    def _visible(solid, cam):
        """The drawn details, cut where the surface turns away from the camera."""
        runs = []
        for colour, width, line in solid.details:
            run = []
            for p, n in line:
                if cam.faces(p, n):
                    run.append(cam.project(p)[:2])
                else:
                    runs.append((colour, width, run))
                    run = []
            runs.append((colour, width, run))
        return [r for r in runs if len(r[2]) > 1]

    def _band(self, y):
        span = max(self.box[3] - self.box[1], 1e-9)
        return max(0, min(BANDS - 1, int((y - self.box[1]) / span * BANDS)))

    def front(self, x, y):
        """Depth of the visible surface at (x, y), or None."""
        best = None
        for ax, ay, az, bx, by, bz, cx, cy, cz in self.bands[self._band(y)]:
            if (x < ax and x < bx and x < cx) or (x > ax and x > bx and x > cx):
                continue
            d = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
            if abs(d) < 1e-12:
                continue
            u = ((x - ax) * (cy - ay) - (y - ay) * (cx - ax)) / d
            v = ((bx - ax) * (y - ay) - (by - ay) * (x - ax)) / d
            if u < -1e-6 or v < -1e-6 or u + v > 1 + 1e-6:
                continue
            z = az + u * (bz - az) + v * (cz - az)
            if best is None or z > best:
                best = z
        return best


def _inside(p, polygons):
    for poly in polygons:
        if len(poly) > 2 and all((b[0] - a[0]) * (p[1] - a[1]) >= (b[1] - a[1]) * (p[0] - a[0])
                                 for a, b in zip(poly, poly[1:] + poly[:1])):
            return True
    return False


def _seam_runs(outlines, other, centre, radius, margin):
    """Stretches of a contour that cross the joint shared with `other` (both lists of polygons).

    Only points at least `margin` inside `other` count: the outer contour stays.
    """
    d = margin * .7
    around = [(margin, 0), (-margin, 0), (0, margin), (0, -margin),
              (d, d), (d, -d), (-d, d), (-d, -d)]
    x0, y0, x1, y1 = (centre[0] - radius - margin, centre[1] - radius - margin,
                      centre[0] + radius + margin, centre[1] + radius + margin)
    near = [o for o in other
            if min(p[0] for p in o) < x1 and max(p[0] for p in o) > x0
            and min(p[1] for p in o) < y1 and max(p[1] for p in o) > y0]
    runs = []
    for o in outlines:
        run = []
        for a, b in zip(o, o[1:] + o[:1]):
            n = max(1, int(max(abs(a[0] - b[0]), abs(a[1] - b[1])) / (radius * .08)))
            for i in range(n):
                p = (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)
                if ((p[0] - centre[0]) ** 2 + (p[1] - centre[1]) ** 2 < radius ** 2
                        and _inside(p, near)
                        and all(_inside((p[0] + dx, p[1] + dy), near) for dx, dy in around)):
                    run.append(p)
                else:
                    runs.append(run)
                    run = []
        if run:
            run.append(o[0])                     # close the loop
        runs.append(run)
    return [r for r in runs if len(r) > 1]


_HAIR = {"hair.in": 0, "head": 1, "hair": 2}      # always painted in this order


def _on_top(a, b):
    """Near ties with a settled answer: arms go over the trunk they hang beside."""
    return a.startswith("upper_arm") and b == "trunk"


def _shoe_first(foot, cam):
    """True when we look into the collar of the shoe, so that the leg comes out towards us."""
    return dot(apply(foot.solid.rot, (0, 1, 0)), cam.back) > .5


def order(shapes, cam):
    """Back-to-front. Each overlapping pair is compared where it overlaps."""
    n = len(shapes)
    behind = [dict() for _ in range(n)]          # behind[i][j] = j must be drawn before i
    for i in range(n):
        a = shapes[i]
        for j in range(i):
            b = shapes[j]
            if (a.box[0] >= b.box[2] or b.box[0] >= a.box[2]
                    or a.box[1] >= b.box[3] or b.box[1] >= a.box[3]):
                continue
            spots = []
            for poly in (_clip(p, q) for p in a.chunks for q in b.chunks):
                if poly:
                    cx, cy = (sum(p[n_] for p in poly) / len(poly) for n_ in (0, 1))
                    step = max(1, len(poly) // 6)
                    spots += [(cx, cy)] + [(cx + (p[0] - cx) * .6, cy + (p[1] - cy) * .6)
                                           for p in poly[::step]]
            score = 0.0
            for x, y in spots:
                za, zb = a.front(x, y), b.front(x, y)
                if za is not None and zb is not None:
                    score += max(-.03, min(.03, za - zb))
            if a.name in _HAIR and b.name in _HAIR:
                score = _HAIR[a.name] - _HAIR[b.name]
            for foot, leg, sign in ((a, b, 1), (b, a, -1)):
                if foot.name.startswith("foot_") and leg.name == "shank_" + foot.name[-1]:
                    score = -sign if _shoe_first(foot, cam) else sign
            score += .012 * len(spots) * (_on_top(a.name, b.name) - _on_top(b.name, a.name))
            if score > 0:
                behind[i][j] = score
            elif score < 0:
                behind[j][i] = -score
    left, out = set(range(n)), []
    while left:
        free = [i for i in left if not any(j in left for j in behind[i])]
        if free:
            pick = min(free, key=lambda i: (shapes[i].depth, i))
        else:                                    # a cycle: break its weakest link
            pick = min(left, key=lambda i: (sum(w for j, w in behind[i].items() if j in left), i))
        left.remove(pick)
        out.append(shapes[pick])
    return out


class Canvas:
    """A list of drawing commands in pixels, written out as SVG or PNG."""

    def __init__(self, width, height, palette=PALETTE):
        self.w, self.h, self.pal, self.cmds = width, height, palette, []

    def shape(self, polygons, fill, stroke=None, width=0):
        """The union of convex polygons, outlined once around the outside."""
        kept = []
        for poly in polygons:
            out = []
            for p, after in zip(poly, poly[1:] + poly[:1]):
                if out:                          # skip points that add under 0.1 px
                    (ax, ay), (bx, by) = out[-1], after
                    base = hypot(bx - ax, by - ay)
                    if base < .2 or abs((bx - ax) * (p[1] - ay) - (by - ay) * (p[0] - ax)) < .1 * base:
                        continue
                out.append(p)
            if len(out) > 2:
                kept.append(out)
        self.cmds.append(("shape", kept, fill, stroke, width))

    def line(self, pts, stroke, width):
        self.cmds.append(("line", pts, stroke, width))

    def text(self, x, y, s, size=16, fill="text", anchor="middle", bold=False):
        self.cmds.append(("text", x, y, s, size, fill, anchor, bold))

    def svg(self):
        c = self.pal
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w:g}" height="{self.h:g}" '
               f'viewBox="0 0 {self.w:g} {self.h:g}" stroke-linejoin="round" stroke-linecap="round">',
               f'<rect width="100%" height="100%" fill="{c["paper"]}"/>']
        for cmd in self.cmds:
            if cmd[0] == "text":
                _, x, y, s, size, fill, anchor, bold = cmd
                weight = ' font-weight="bold"' if bold else ""
                out.append(f'<text x="{x:.1f}" y="{y:.1f}" font-family="Arial, Helvetica, sans-serif" '
                           f'font-size="{size:g}" fill="{c[fill]}" text-anchor="{anchor}"{weight}>'
                           f'{escape(s)}</text>')
                continue
            if cmd[0] == "shape":
                path = "".join("M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in poly) + "Z"
                               for poly in cmd[1])
                if cmd[3]:                       # half of the stroke ends up under the fill
                    out.append(f'<path d="{path}" fill="none" stroke="{c[cmd[3]]}" '
                               f'stroke-width="{cmd[4] * 2:.2f}"/>')
                out.append(f'<path d="{path}" fill="{c[cmd[2]]}"/>')
            else:
                pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in cmd[1])
                out.append(f'<polyline points="{pts}" fill="none" stroke="{c[cmd[2]]}" '
                           f'stroke-width="{cmd[3]:.2f}"/>')
        return "\n".join(out + ["</svg>\n"])

    def png(self, path, scale=1):
        try:
            from PIL import Image, ImageDraw, ImageFont
        except ImportError:
            raise SystemExit("PNG output needs Pillow: pip install pillow (SVG works without it)")
        ss = 3
        k = scale * ss
        img = Image.new("RGB", (round(self.w * k), round(self.h * k)), self.pal["paper"])
        d = ImageDraw.Draw(img)

        def stroke(pts, color, width):
            w = max(1, round(width * k))
            d.line(pts, fill=color, width=w)
            r = w / 2
            for x, y in pts:                     # round joins and caps
                d.ellipse((x - r, y - r, x + r, y + r), fill=color)
        for cmd in self.cmds:
            if cmd[0] == "text":
                _, x, y, s, size, fill, anchor, bold = cmd
                font = None
                for f in (("arialbd.ttf", "DejaVuSans-Bold.ttf") if bold else ("arial.ttf", "DejaVuSans.ttf")):
                    try:
                        font = ImageFont.truetype(f, round(size * k))
                        break
                    except OSError:
                        pass
                font = font or ImageFont.load_default(round(size * k))
                d.text((x * k, y * k), s, font=font, fill=self.pal[fill],
                       anchor={"middle": "ms", "start": "ls", "end": "rs"}[anchor])
                continue
            if cmd[0] == "shape":
                polys = [[(x * k, y * k) for x, y in poly] for poly in cmd[1]]
                if cmd[3]:
                    for poly in polys:
                        stroke(poly + poly[:1], self.pal[cmd[3]], cmd[4] * 2)
                for poly in polys:
                    d.polygon(poly, fill=self.pal[cmd[2]])
            else:
                stroke([(x * k, y * k) for x, y in cmd[1]], self.pal[cmd[2]], cmd[3])
        img.resize((round(self.w * scale), round(self.h * scale)), Image.LANCZOS).save(path)


def paint(canvas, solids, cam, to_px, line=1.8, seams=()):
    """Draw solids with their floor shadow. to_px maps camera x, y to pixels.

    seams: (part, part, world point, radius, colour), joints without a contour.
    """
    def px(polys):
        return [[to_px(*p) for p in poly] for poly in polys]

    if cam.elevation > 3:
        canvas.shape(px(hull([cam.project((p[0], 0.0, p[2])) for p in s.points[i:j]])
                        for s in solids if s.volume and not hasattr(s, "quads")
                        for i, j in s.chunks), "shadow")
    a, b = to_px(0, 0), to_px(1, 0)
    margin = 1.5 * line / hypot(b[0] - a[0], b[1] - a[1])
    groups = {}
    marks = [s for s in solids if getattr(s, "after", ())]
    for i, s in enumerate(solids):
        if s in marks:
            continue
        if hasattr(s, "quads") and not _shown(s, [cam.project(p) for p in s.points]):
            continue                             # a shell can be edge-on or fully hidden
        groups.setdefault(s.weld or i, []).append(s)
    done = {}
    for sh in order([_Shape(g, cam) for g in groups.values()], cam):
        width = line * sh.solid.line
        for fill, w, outlines, details in sh.layers:
            canvas.shape(px(outlines), fill, "ink" if w else None, line * w)
            for a, b, point, radius, cover in seams:
                # the nape works one way only: a head painted over the neck keeps its jaw line
                other = done.get(b if sh.name == a else a if sh.name == b and b != "head" else None)
                if other and cover == fill:      # same material on both sides: no contour
                    same = [o for f, _, polys, _ in other.layers if f == fill for o in polys]
                    for run in px(_seam_runs(outlines, same, cam.project(point), radius, margin)):
                        canvas.line(run, fill, width * 2.3)
            for colour, weight, run in details:
                canvas.line([to_px(*p) for p in run], colour, line * weight)
        done[sh.name] = sh
        for mark in marks:
            if sh.name in mark.after and all(name in done for name in mark.after):
                hosts = [done[name] for name in mark.after]
                for colour, weight, run in _Shape._visible(mark, cam):
                    # keep the points well inside the outline of the parts that carry them
                    run = [p for p in run if all(
                        any(h.front(p[0] + dx, p[1] + dy) is not None for h in hosts)
                        for dx, dy in ((margin, 0), (-margin, 0), (0, margin), (0, -margin)))]
                    if len(run) > 2:
                        canvas.line([to_px(*p) for p in run], colour, line * weight)
