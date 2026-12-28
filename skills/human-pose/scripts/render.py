#!/usr/bin/env python3
"""Render a pose description (JSON) to SVG or PNG."""
import argparse
import json
import sys
import textwrap
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from posekit.checks import check                               # noqa: E402
from posekit.contacts import aim, normalise_contacts, reach, touch  # noqa: E402
from posekit.draw import VIEWS, Camera, Canvas, paint          # noqa: E402
from posekit.mannequin import build, seams_for                            # noqa: E402
from posekit.props import FURNITURE, bar_ends, build_props, normalise_props, over  # noqa: E402
from posekit.skeleton import BODIES, PoseError, normalise, solve       # noqa: E402
from posekit.vec import sub                                    # noqa: E402


PRESETS = Path(__file__).resolve().parent.parent / "presets"


def _plain(name):
    """'Vīrabhadrāsana II Pose' -> 'virabhadrasanaii', so that spelling and accents do not matter."""
    letters = "".join(c for c in unicodedata.normalize("NFKD", str(name).lower()) if c.isascii() and c.isalnum())
    return letters.removesuffix("pose").replace("sh", "s")


def load_preset(name):
    """A preset by its file name or by any of the "names" inside it."""
    files = {p.stem: p for p in sorted(PRESETS.rglob("*.json"))}
    for path in files.values():
        preset = json.loads(path.read_text(encoding="utf-8"))
        if _plain(name) in map(_plain, [path.stem, *preset.pop("names", [])]):
            return preset
    raise PoseError(f"unknown preset '{name}', use one of {', '.join(sorted(files))}")


def _changed(base, changes):
    """Mappings are merged, anything else is replaced. 'knee' also replaces 'knee_l' and 'knee_r'."""
    out = {k: v for k, v in base.items() if not (k[-2:] in ("_l", "_r") and k[:-2] in changes)}
    for k, v in changes.items():
        out[k] = _changed(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def expand(spec):
    """Turn {"preset": an exercise} into its frames, changed by the rest of the spec."""
    preset = load_preset(spec["preset"]) if "preset" in spec else {}
    if "frames" not in preset:
        return spec
    frames = preset.pop("frames")
    changes = spec.get("frames", [{}] * len(frames))
    if not isinstance(changes, list) or len(changes) != len(frames) or not all(isinstance(c, dict) for c in changes):
        raise PoseError(f"{spec['preset']} has {len(frames)} frames: give a list with the changes to each, {{}} for none")
    out = _changed(preset, {k: v for k, v in spec.items() if k not in ("preset", "frames")})
    out["frames"] = [_changed(f, c) for f, c in zip(frames, changes)]
    return out


class Figure:
    """One posed body with its props."""

    def __init__(self, spec, frame=None, before=None):
        """frame: changes to spec in a sequence. before: the previous Figure, whose contacts stay put."""
        frame = frame or {}
        given = {**spec, **frame}
        base = load_preset(given["preset"]) if "preset" in given else {}
        if "frames" in base:
            raise PoseError(f"'{given['preset']}' is a whole exercise: use it as the preset of the drawing, not of a frame")
        pose, contacts = None, None
        for layer in (base, spec, frame):
            pose = normalise(layer.get("pose", {}), pose)
            contacts = normalise_contacts(layer.get("contacts", {}), contacts)
        spec = {**base, **given}
        body = spec.get("body", "male")
        if body not in BODIES:
            raise PoseError(f"unknown body '{body}', use one of {', '.join(BODIES)}")
        self.height = H = spec.get("height", BODIES[body]["height"])
        props = normalise_props(spec.get("props", []))
        tops = {"floor": 0.0, **{n: p["size"][1] for n, p in props.items()
                                 if p["type"] in FURNITURE and p["type"] != "wall"}}
        seat = spec.get("on")
        if seat is not None and (seat not in props or seat not in tops):
            raise PoseError(f"on: no prop called '{seat}' to rest on")

        joints = solve(pose, H, body=body)
        root = joints["pelvis"][0]
        planted = {n: before.spots[n] for n in contacts if before and contacts[n] == before.contacts.get(n)
                   and n in before.spots}
        if planted:                              # feet that stay put carry the body along
            gaps = [sub(p, touch(joints, n, True, H)[0]) for n, p in planted.items()]
            root = (root[0] + sum(g[0] for g in gaps) / len(gaps), root[1],
                    root[2] + sum(g[2] for g in gaps) / len(gaps))
            joints = solve(pose, H, root=root, body=body)
        if spec.get("ground", True):             # the lowest point rests on the floor, or on the seat
            # an arm that is still to be placed does not hold the body up
            loose = tuple(f"{part}_{n[-1]}" for n in contacts if n.startswith("hand")
                          for part in ("hand", "forearm", "upper_arm"))
            low = [p[1] for s in build(joints, pose, H, body) if not s.name.startswith(loose) for p in s.points
                   if seat is None or over(props[seat], p)]
            if not low:
                raise PoseError(f"on: the figure is not above '{seat}', move the prop with \"at\"")
            root = (root[0], root[1] - min(low) + tops[seat or "floor"], root[2])
        elif any(n.startswith("hand") for n in contacts):    # in the air, the body hangs from its hands
            bars = {n: bar_ends(p, joints, H) for n, p in props.items() if p["type"] == "barbell"}
            gaps = [sub(g[0], touch(joints, n, g[2] == "flat", H)[0])
                    for n, g in aim(contacts, joints, tops, bars, planted, H).items() if n.startswith("hand")]
            root = tuple(r + sum(axis) / len(gaps) for r, axis in zip(root, zip(*gaps)))

        for _ in range(5):
            joints = solve(pose, H, root=root, body=body)
            bars = {n: bar_ends(p, joints, H) for n, p in props.items() if p["type"] == "barbell"}
            goals = aim(contacts, joints, tops, bars, planted, H)
            for n, goal in goals.items():        # curled fingers would sink into the surface
                if goal[2] == "flat" and pose.get(n) == "relaxed":
                    pose[n] = "open"
            joints, missed = reach(pose, goals, root, H, body)
            if not spec.get("ground", True):
                break
            if seat is None:                     # a limb too short for the floor lowers the whole body
                gap = max((m for n, m in missed.items() if contacts[n] == "floor"), default=0)
                if gap >= .003:                  # but not through the floor
                    placed = tuple(f"{part}_{n[-1]}" for n in contacts for part in (
                        ("hand", "forearm", "upper_arm") if n.startswith("hand") else ("foot", "shank", "thigh")))
                    gap = min(gap, max(0, min(p[1] for s in build(joints, pose, H, body)
                                              if not s.name.startswith(placed) for p in s.points)))
            else:                                # moved legs must not sink into the seat, nor leave it
                gap = min((p[1] for s in build(joints, pose, H, body) for p in s.points if over(props[seat], p)),
                          default=tops[seat]) - tops[seat]
            if abs(gap) < .003:
                break
            root = (root[0], root[1] - gap, root[2])
        self.pose, self.joints, self.root, self.body, self.contacts = pose, joints, root, body, contacts
        self.spots = {n: g[0] for n, g in goals.items() if g[2] == "flat"}
        self.solids = build(joints, pose, H, body)
        self.props = build_props(props, joints, H)
        used = {tops[c] for c in [*contacts.values(), seat or "floor"] if isinstance(c, str) and c in tops}
        self.warnings = check(pose, joints, self.solids, H, missed, _views(spec), spec.get("balance", True),
                              [s for s in self.props if s.name in props and props[s.name]["type"] in FURNITURE],
                              used)


def _views(spec):
    views = spec.get("views", ["left"] if "frames" in spec else ["front", "left"])
    for v in views:
        if v not in VIEWS:
            raise PoseError(f"unknown view '{v}', use one of {', '.join(VIEWS)}")
    return views


def _wrap(text, width):
    letter = 16 if any(unicodedata.east_asian_width(c) in "WF" for c in text) else 8
    return textwrap.wrap(text, int((width - 16) / letter))


def render(spec):
    """Returns the drawing and the list of warnings about the poses."""
    spec = expand(spec)
    views, frames = _views(spec), spec.get("frames")
    if frames is None:
        figures = [Figure(spec)]
        warnings = figures[0].warnings
        rows = [[(figures[0], v, v) for v in views]]
    else:
        if not isinstance(frames, list) or not frames or not all(isinstance(f, dict) for f in frames):
            raise PoseError("frames: expected a list of poses")
        figures, warnings = [], []
        for n, f in enumerate(frames, 1):
            try:
                figures.append(Figure(spec, f, figures[-1] if figures else None))
            except PoseError as e:
                raise PoseError(f"frame {n}: {e}") from None
            warnings += [f"frame {n}: {w}" for w in figures[-1].warnings]
        rows = [[(fig, v, f"{n}. {f.get('caption', '')}".rstrip(". ") if v == views[-1] else "")
                 for n, (fig, f) in enumerate(zip(figures, frames), 1)] for v in views]

    size, pad = spec.get("size", 560), 24
    cells = []                                   # (figure, camera, label, x0, x1, y0, y1)
    for row in rows:
        line = []
        for fig, v, label in row:
            cam = Camera(*VIEWS[v])
            points = [p for s in [*fig.solids, *fig.props] for p in s.points]
            pts = [cam.project(p) for p in points]
            pts += [cam.project((p[0], 0, p[2])) for p in points]     # keep room for the floor and the shadow
            line.append((fig, cam, label, min(p[0] for p in pts), max(p[0] for p in pts),
                         min(p[1] for p in pts), max(p[1] for p in pts)))
        if frames is not None:                   # one floor for the whole row
            low, high = min(c[5] for c in line), max(c[6] for c in line)
            line = [(*c[:5], low, high) for c in line]
        cells.append(line)
    scale = (size - 2 * pad) / max(c[6] - c[5] for line in cells for c in line)
    widths = [max(200, *((line[i][4] - line[i][3]) * scale + 2 * pad for line in cells))
              for i in range(len(cells[0]))]
    labels = [[_wrap(c[2], w) for c, w in zip(line, widths)] for line in cells]
    heights = [size + 14 + 20 * max(map(len, row)) for row in labels]
    canvas = Canvas(round(sum(widths)), sum(heights))
    top = 0
    for line, texts, h in zip(cells, labels, heights):
        x = 0
        for (fig, cam, _, x0, x1, y0, _), text, w in zip(line, texts, widths):
            ox, oy = x + w / 2 - (x0 + x1) / 2 * scale, top + size - pad + y0 * scale

            def px(a, b, ox=ox, oy=oy):
                return ox + a * scale, oy - b * scale
            if abs(cam.elevation) < 1:
                fy = px(*cam.project((0, 0, 0))[:2])[1]
                canvas.line([(x + 14, fy + 1), (x + w - 14, fy + 1)], "floor", 1.5)
            paint(canvas, [*fig.solids, *fig.props], cam, px, seams=seams_for(fig.joints, fig.height))
            for n, t in enumerate(text):
                canvas.text(x + w / 2, top + size + 18 + 20 * n, t, 15, "muted")
            x += w
        top += h
    return canvas, warnings


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("spec", nargs="?", help="pose JSON file, or - for stdin")
    ap.add_argument("-o", "--out", action="append", help="output .svg or .png (repeatable)")
    ap.add_argument("--list", action="store_true", help="print every preset with its other names")
    args = ap.parse_args()
    if args.list:
        for p in sorted(PRESETS.rglob("*.json"), key=lambda p: (p.parent != PRESETS, p)):
            names = json.loads(p.read_text(encoding="utf-8")).get("names", [])
            print(p.relative_to(PRESETS).with_suffix("").as_posix() + (f": {', '.join(names)}" if names else ""))
        return
    if not args.spec or not args.out:
        ap.error("give a spec and at least one -o output, or --list")
    try:
        raw = (sys.stdin.buffer.read().decode("utf-8") if args.spec == "-" else
               Path(args.spec).read_text(encoding="utf-8"))
        canvas, warnings = render(json.loads(raw))
    except (PoseError, ValueError, OSError) as e:
        sys.exit(f"error: {e}")
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    for out in args.out:
        if out.endswith(".png"):
            canvas.png(out)
        elif out.endswith(".svg"):
            Path(out).write_text(canvas.svg(), encoding="utf-8")
        else:
            sys.exit(f"error: {out}: use .svg or .png")


if __name__ == "__main__":
    main()
