from __future__ import annotations

import math
from typing import Iterable, Mapping, Optional, Tuple

Point = Tuple[float, float]


def _xy(p: Mapping[str, float] | Tuple[float, float] | None) -> Optional[Point]:
    if p is None:
        return None
    if isinstance(p, Mapping):
        if "x" not in p or "y" not in p:
            return None
        return float(p["x"]), float(p["y"])
    return float(p[0]), float(p[1])


def distance(a: Mapping[str, float] | Point | None, b: Mapping[str, float] | Point | None) -> Optional[float]:
    pa = _xy(a)
    pb = _xy(b)
    if pa is None or pb is None:
        return None
    return math.hypot(pa[0] - pb[0], pa[1] - pb[1])


def midpoint(a: Mapping[str, float] | Point | None, b: Mapping[str, float] | Point | None) -> Optional[Point]:
    pa = _xy(a)
    pb = _xy(b)
    if pa is None or pb is None:
        return None
    return (pa[0] + pb[0]) / 2.0, (pa[1] + pb[1]) / 2.0


def angle_degrees(a: Mapping[str, float] | Point | None, b: Mapping[str, float] | Point | None, c: Mapping[str, float] | Point | None) -> Optional[float]:
    """Angle ABC in degrees. Returns None when any point is missing."""
    pa = _xy(a)
    pb = _xy(b)
    pc = _xy(c)
    if pa is None or pb is None or pc is None:
        return None

    v1 = (pa[0] - pb[0], pa[1] - pb[1])
    v2 = (pc[0] - pb[0], pc[1] - pb[1])
    n1 = math.hypot(v1[0], v1[1])
    n2 = math.hypot(v2[0], v2[1])
    if n1 < 1e-6 or n2 < 1e-6:
        return None
    cosv = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)))
    return math.degrees(math.acos(cosv))


def line_deviation(point: Point, line_a: Point, line_b: Point) -> float:
    """Perpendicular distance from point to line segment AB, in pixels."""
    px, py = point
    ax, ay = line_a
    bx, by = line_b
    dx = bx - ax
    dy = by - ay
    denom = math.hypot(dx, dy)
    if denom < 1e-6:
        return math.hypot(px - ax, py - ay)
    return abs(dy * px - dx * py + bx * ay - by * ax) / denom


def vertical_tilt_degrees(top: Point | None, bottom: Point | None) -> Optional[float]:
    """Absolute tilt of the top-bottom vector from the image vertical axis."""
    if top is None or bottom is None:
        return None
    dx = top[0] - bottom[0]
    dy = top[1] - bottom[1]
    if abs(dy) < 1e-6 and abs(dx) < 1e-6:
        return None
    return abs(math.degrees(math.atan2(dx, -dy)))


def safe_mean(values: Iterable[Optional[float]]) -> Optional[float]:
    vals = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not vals:
        return None
    return sum(vals) / len(vals)


def percentile(values: Iterable[Optional[float]], pct: float) -> Optional[float]:
    vals = sorted(float(v) for v in values if v is not None and math.isfinite(float(v)))
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    k = (len(vals) - 1) * pct / 100.0
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return vals[int(k)]
    return vals[f] * (c - k) + vals[c] * (k - f)
