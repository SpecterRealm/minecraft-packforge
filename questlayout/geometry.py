"""Boxes and segments. A quest is a square of side ``size`` centred on (x, y)."""

from __future__ import annotations

EPS = 1e-6


def box(q):
    h = q.size / 2.0
    return (q.x - h, q.y - h, q.x + h, q.y + h)


def boxes_overlap(a, b) -> bool:
    """True when the two boxes share area (touching edges do not count)."""
    return a[0] < b[2] - EPS and b[0] < a[2] - EPS and a[1] < b[3] - EPS and b[1] < a[3] - EPS


def segment_hits_box(p, q, b) -> bool:
    """True when the segment p-q passes through the open interior of box b (Liang-Barsky)."""
    x0, y0 = p
    dx, dy = q[0] - x0, q[1] - y0
    xmin, ymin, xmax, ymax = b[0] + EPS, b[1] + EPS, b[2] - EPS, b[3] - EPS
    if xmin >= xmax or ymin >= ymax:
        return False
    t0, t1 = 0.0, 1.0
    for pk, qk in ((-dx, x0 - xmin), (dx, xmax - x0), (-dy, y0 - ymin), (dy, ymax - y0)):
        if abs(pk) < 1e-12:
            if qk <= 0:
                return False
            continue
        t = qk / pk
        if pk < 0:
            if t > t1:
                return False
            t0 = max(t0, t)
        else:
            if t < t0:
                return False
            t1 = min(t1, t)
    return t0 < t1 - 1e-9


def _orient(a, b, c) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def segments_cross(a, b, c, d) -> bool:
    """True when segments a-b and c-d cross at a single interior point."""
    o1, o2, o3, o4 = _orient(a, b, c), _orient(a, b, d), _orient(c, d, a), _orient(c, d, b)
    return ((o1 > EPS and o2 < -EPS) or (o1 < -EPS and o2 > EPS)) and (
        (o3 > EPS and o4 < -EPS) or (o3 < -EPS and o4 > EPS)
    )


def bezier(p0, c1, c2, p3, segments):
    """``segments + 1`` points along the cubic Bézier p0 -> p3 with control points c1 and c2, ends included."""
    out = []
    for i in range(segments + 1):
        t = i / segments
        u = 1.0 - t
        a, b, c, d = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
        out.append((a * p0[0] + b * c1[0] + c * c2[0] + d * p3[0], a * p0[1] + b * c1[1] + c * c2[1] + d * p3[1]))
    return out


def path_hits_box(path, b) -> bool:
    """True when the polyline ``path`` passes through the open interior of box b."""
    return any(segment_hits_box(path[i], path[i + 1], b) for i in range(len(path) - 1))


def _inside_segment(v, a, b) -> bool:
    """True when v lies on segment a-b and is not one of its ends."""
    if abs(_orient(a, b, v)) > EPS or min(abs(v[0] - a[0]) + abs(v[1] - a[1]), abs(v[0] - b[0]) + abs(v[1] - b[1])) <= EPS:
        return False
    return min(a[0], b[0]) - EPS <= v[0] <= max(a[0], b[0]) + EPS and min(a[1], b[1]) - EPS <= v[1] <= max(a[1], b[1]) + EPS


def _vertex_crosses(p, q) -> bool:
    """True when an inner vertex of polyline p lies inside a segment of q and p's neighbouring points are on opposite
    sides of it: the crossing segments_cross misses because it falls exactly on a sample point."""
    for i in range(1, len(p) - 1):
        for j in range(len(q) - 1):
            a, b = q[j], q[j + 1]
            if _inside_segment(p[i], a, b):
                o1, o2 = _orient(a, b, p[i - 1]), _orient(a, b, p[i + 1])
                if (o1 > EPS and o2 < -EPS) or (o1 < -EPS and o2 > EPS):
                    return True
    return False


def paths_cross(p, q) -> bool:
    """True when polylines p and q cross. Two-point paths give the same answer as segments_cross."""
    for i in range(len(p) - 1):
        for j in range(len(q) - 1):
            if segments_cross(p[i], p[i + 1], q[j], q[j + 1]):
                return True
    return _vertex_crosses(p, q) or _vertex_crosses(q, p)
