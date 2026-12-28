#!/usr/bin/env python3
"""Measure body cross-sections on the MakeHuman base mesh (mesh and shapes are CC0).

Development aid, not needed to use the skill: it produced the girth tables in
posekit/mannequin.py. Usage: python tools/measure_makehuman.py FOLDER, where FOLDER holds
base.obj and the *.target files named in SHAPES, from the makehumancommunity/makehuman repo.
All figures are fractions of body height.
"""
import sys
from math import hypot
from pathlib import Path

SHAPES = {  # body: {target file: weight}. Muscle is between average (0) and maximum (1).
    "male": {"caucasian-male-young": 1, "universal-male-young-averagemuscle-averageweight": 1,
             "universal-male-young-maxmuscle-averageweight": .65},
    "female": {"caucasian-female-young": 1, "universal-female-young-averagemuscle-averageweight": 1,
               "universal-female-young-maxmuscle-averageweight": .5},
}


def load(folder, body):
    verts, faces, group = [], {}, None
    for line in open(folder / "base.obj", encoding="utf-8"):
        p = line.split()
        if not p:
            continue
        if p[0] == "v":
            verts.append([float(c) for c in p[1:4]])
        elif p[0] == "g":
            group = p[1]
        elif p[0] == "f":
            faces.setdefault(group, []).append([int(c.split("/")[0]) - 1 for c in p[1:]])
    for name, weight in SHAPES[body].items():
        for line in open(folder / f"{name}.target", encoding="utf-8"):
            if line.strip() and not line.startswith("#"):
                i, *d = line.split()
                for k in range(3):
                    verts[int(i)][k] += weight * float(d[k])
    skin = faces["body"]
    ids = {i for f in skin for i in f}
    low = min(verts[i][1] for i in ids)
    H = max(verts[i][1] for i in ids) - low
    verts = [(x / H, (y - low) / H, z / H) for x, y, z in verts]
    joints = {}
    for g, fs in faces.items():
        if g.startswith("joint-"):
            pts = [verts[i] for i in {i for f in fs for i in f}]
            joints[g[6:]] = tuple(sum(c) / len(pts) for c in zip(*pts))
    return verts, skin, joints


def loops(verts, faces, height):
    """Closed curves where the plane y = height cuts the mesh, as lists of (x, z)."""
    links, spot = {}, {}
    for f in faces:
        cut = []
        for a, b in zip(f, f[1:] + f[:1]):
            ya, yb = verts[a][1] - height, verts[b][1] - height
            if (ya > 0) != (yb > 0):
                key, t = (min(a, b), max(a, b)), ya / (ya - yb)
                spot[key] = tuple(verts[a][k] + (verts[b][k] - verts[a][k]) * t for k in (0, 2))
                cut.append(key)
        for a, b in zip(cut[::2], cut[1::2]):
            links.setdefault(a, []).append(b)
            links.setdefault(b, []).append(a)
    seen, out = set(), []
    for start in links:
        stack, part = [start], []
        while stack:
            k = stack.pop()
            if k not in seen:
                seen.add(k)
                part.append(spot[k])
                stack += links[k]
        if part:
            out.append(part)
    return out


def hang(points, top, end):
    """Turn a bone so that it hangs along -Y from the origin (shortest rotation)."""
    d = [end[k] - top[k] for k in range(3)]
    n = hypot(*d)
    ux, uy, uz = (c / n for c in d)
    # rotation taking u to (0, -1, 0): R = I + K + K^2 / (1 + c), with c = -uy, axis = u x (0,-1,0)
    vx, vz, c = uz, -ux, -uy
    s = 1 / (1 + c)
    R = ((1 - s * vz * vz, -vz, s * vx * vz), (vz, 1 - s * (vx * vx + vz * vz), -vx),
         (s * vx * vz, vx, 1 - s * vx * vx))
    return [tuple(sum(r[k] * (p[k] - top[k]) for k in range(3)) for r in R) for p in points], n


def main():
    folder = Path(sys.argv[1])
    for body in SHAPES:
        verts, skin, j = load(folder, body)
        hip, sho = j["l-upper-leg"], j["l-shoulder"]
        print(f"\n== {body}: joints (x, y, z)")
        for k in ("l-ankle", "l-knee", "l-upper-leg", "l-shoulder", "neck", "head", "head-2", "jaw"):
            print(f"  {k:12}", *(f"{c:7.4f}" for c in j[k]))
        print("  trunk: height, z shift, half width, half depth")
        for i in range(46, 90, 2):
            y = i / 100
            f = max(0, min(1, (y - hip[1]) / (sho[1] - hip[1])))
            z0 = hip[2] + (sho[2] - hip[2]) * f
            loop = min(loops(verts, skin, y), key=lambda q: min(abs(x) for x, _ in q))
            near = [(x, z) for x, z in loop if abs(x) <= sho[0] + .012]
            zs = [z for _, z in near]
            print(f"  {y:.2f} {(max(zs) + min(zs)) / 2 - z0:7.4f} {max(abs(x) for x, _ in near):7.4f}"
                  f" {(max(zs) - min(zs)) / 2:7.4f}")
        for name, a, b in (("upper arm", "l-shoulder", "l-elbow"), ("forearm", "l-elbow", "l-hand"),
                           ("thigh", "l-upper-leg", "l-knee"), ("shank", "l-knee", "l-ankle")):
            pts, n = hang(verts, j[a], j[b])
            print(f"  {name}, length {n:.4f}: fraction, x shift, z shift, half width, half depth")
            for t in range(0, 101, 10):
                loop = min(loops(pts, skin, -t / 100 * n),
                           key=lambda q: hypot(sum(x for x, _ in q) / len(q), sum(z for _, z in q) / len(q)))
                xs, zs = [x for x, _ in loop], [z for _, z in loop]
                print(f"  {t / 100:.1f}", *(f"{v:7.4f}" for v in (
                    (max(xs) + min(xs)) / 2, (max(zs) + min(zs)) / 2,
                    (max(xs) - min(xs)) / 2, (max(zs) - min(zs)) / 2)))
        foot = [verts[i] for i in {i for f in skin for i in f} if verts[i][1] < .03 and verts[i][0] > 0]
        az = j["l-ankle"][2]
        print(f"  foot: heel {min(p[2] for p in foot) - az:.4f}, toe {max(p[2] for p in foot) - az:.4f},"
              f" width {max(p[0] for p in foot) - min(p[0] for p in foot):.4f}")


if __name__ == "__main__":
    main()
