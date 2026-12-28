"""Tiny vector and 3x3 matrix helpers (standard library only).

World axes: +Y up, +Z where the figure faces, +X the figure's own LEFT.
"""
from math import cos, radians, sin, sqrt

IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def length(a):
    return sqrt(dot(a, a))


def unit(a):
    n = length(a)
    return mul(a, 1 / n) if n > 1e-9 else (0.0, 0.0, 0.0)


def apply(m, v):
    return (dot(m[0], v), dot(m[1], v), dot(m[2], v))


def matmul(a, b):
    cols = tuple(zip(*b))
    return tuple(tuple(dot(row, c) for c in cols) for row in a)


def chain(*matrices):
    out = IDENTITY
    for m in matrices:
        out = matmul(out, m)
    return out


def rx(deg):
    c, s = cos(radians(deg)), sin(radians(deg))
    return ((1, 0, 0), (0, c, -s), (0, s, c))


def ry(deg):
    c, s = cos(radians(deg)), sin(radians(deg))
    return ((c, 0, s), (0, 1, 0), (-s, 0, c))


def rz(deg):
    c, s = cos(radians(deg)), sin(radians(deg))
    return ((c, -s, 0), (s, c, 0), (0, 0, 1))
