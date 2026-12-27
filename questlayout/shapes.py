"""Shapes: a chapter's longest chain drawn along a ring, gear, spiral, snake or wave, or its hub drawn as a star.

These started as hand-made chapters in Questlab, where every quest sits on the shape. A real chapter has side branches,
so the main line is pinned to the shape and the search from ``flow`` finds room for the rest round it. A shape is only
offered when the chapter has the chain (or the hub) for it: see ``MIN_CHAIN`` and ``shapes_for``.
"""
from __future__ import annotations

import math

from .flow import _Board, _branches, _clashes, _middle, _roomier, _search

WIDTH, HEIGHT = 24.0, 17.0
MIN_CHAIN = {"ring": 6, "gear": 15, "spiral": 9, "spiral_in": 9, "snake": 12, "wave": 6}
MIN_HUB = 4
SHAPES = ("star", *MIN_CHAIN)
SPACING = 2.0                  # least distance between two quests that follow each other on the shape


class _Free(_Board):
    """Lines may run any way: the shape gives the direction."""
    back_cost = flat_cost = slant_cost = 0.0
    reach_x = reach_y = (-2, -1.5, -1, 0, 0, 1, 1.5, 2)


class _Out(_Free):
    """A line should run away from the middle."""

    def line_cost(self, a, b, p, q):
        near = math.hypot(p[0] / 1.4, p[1]) + 0.5 - math.hypot(q[0] / 1.4, q[1])
        return 4.0 + 3.0 * near if near > 0 and (a, b) not in self.back else 0.0


def main_line(g) -> list[str]:
    """The longest chain of quests, each needing the one before; on a tie the one with most quests hanging off it."""
    best = {}
    for i in reversed(g.topo_order()):
        tail = max((best[s] for s in g.dag_succs(i)), key=lambda t: (len(t[1]), t[0], t[1]), default=(0, ()))
        best[i] = (tail[0] + len(g.dag_succs(i)), (i, *tail[1]))
    return list(max(best.values(), key=lambda t: (len(t[1]), t[0], t[1]))[1]) if best else []


def _along(curve, n, gap):
    """n points on ``curve(t)``, t from 0 up, each ``gap`` from the one before in a straight line."""
    out, t = [curve(0.0)], 0.0
    while len(out) < n:
        while math.dist(curve(t), out[-1]) < gap:
            t += 0.002
        out.append(curve(t))
    return out


def _ring(n, turn, flip, teeth=False):
    """Points round an oval with a gap left open between the last and the first, so it is clear where it starts."""
    for scale in [s / 20 for s in range(8, 21)]:
        rx, ry = 10.5 * scale, 7.0 * scale
        pts = []
        for k in range(n):
            a = turn + flip * 2 * math.pi * k / (n + 0.6)
            r = (1.0 if k % 4 in (0, 1) else 0.68) if teeth else 1.0
            pts.append((rx * r * math.cos(a), ry * r * math.sin(a)))
        if min(math.dist(a, b) for a, b in zip(pts, pts[1:])) >= SPACING * 1.15 and scale >= 0.6:
            return pts
    return pts


def _points(shape, n, turn, flip, gap):
    if shape in ("ring", "gear"):
        return _ring(n, turn, flip, shape == "gear")
    if shape in ("spiral", "spiral_in"):
        pts = _along(lambda t: ((1.2 + 0.62 * t) * 1.25 * math.cos(turn + flip * t), (1.2 + 0.62 * t) * 0.85 * math.sin(turn + flip * t)), n, gap)
        return pts[::-1] if shape == "spiral_in" else pts
    if shape == "snake":
        rows = 2 if n <= 14 else 3
        per = math.ceil((n - rows + 1) / rows)
        out, y = [], -(rows - 1) * 2.75
        for r in range(rows):
            xs = [(k - (per - 1) / 2) * gap for k in range(per)]
            xs = xs[::-1] if r % 2 else xs
            out += [(x * flip, y) for x in xs]
            out.append((xs[-1] * flip + math.copysign(gap * 0.75, xs[-1] * flip), y + 2.75))
            y += 5.5
        return out[:n]
    step = min(3.0, 21.0 / max(1, n - 1))                                   # wave
    return [((k - (n - 1) / 2) * step, flip * 2.5 * math.sin(turn + k * math.pi / 2.5)) for k in range(n)]


def _half(v):
    return round(v * 2) / 2 + 0.0


def _hang(g, pos):
    """A first place for every quest not on the shape: just outside the quest it hangs off."""
    for i in g.topo_order() + [q.id for q in g.quests]:
        if i in pos:
            continue
        near = next((d for d in g.dag_preds(i) if d in pos), None) or next((s for s in g.dag_succs(i) if s in pos), None)
        x, y = pos[near] if near else (0.0, 0.0)
        r = math.hypot(x, y) or 1.0
        pos[i] = (_half(x + 2 * x / r), _half(y + 2 * y / r))
    return pos


def _best(g, starts, board, fixed, grid, tries):
    groups, best = _branches(g), None
    moves = min(16000, 320 * len(g.quests))
    for n, start in enumerate(starts):
        cost, pos = _search(g, start, WIDTH, HEIGHT, n + 1, moves, groups, board, frozenset(fixed), 1.0)
        pos = _middle(g, pos, grid)
        key = (_clashes(g, pos, WIDTH, HEIGHT), cost)
        if best is None or key < best[0]:
            best = (key, pos)
        if n + 1 >= tries and best[0][0] == 0:
            break
    return best[1]


def _on_line(g, shape, grid=0.5):
    line = main_line(g)
    starts = []
    for gap in (2.75, 2.25):
        for flip in (1, -1):
            for turn in (math.pi, math.pi / 2):
                pts = _points(shape, len(line), turn, flip, gap)
                cx, cy = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2, (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2
                starts.append(_hang(g, {i: (_half(x - cx), _half(y - cy)) for i, (x, y) in zip(line, pts)}))
    return _best(g, starts, _Free, line, grid, 4)


def star(g, grid=0.5):
    """The hub in the middle, each branch an arm of its own running out."""
    from .patterns import _centre
    hub = g.hub()
    starts = [_centre(g, grid, 0.5, c, t, a) for t in (0, 1) for c in (False, True) for a in (1.5, 1.0)]
    return _roomier(g, _best(g, starts, _Out, [hub], grid, 3), WIDTH, HEIGHT, grid)


def shapes_for(g) -> list[str]:
    """The shapes this chapter is long or wide enough for."""
    if not g.quests:
        return []
    n = len(main_line(g))
    return (["star"] if len(g.dag_succs(g.hub())) >= MIN_HUB else []) + [s for s, least in MIN_CHAIN.items() if n >= least]


def draw(g, shape, grid=0.5) -> dict:
    """{quest id: (x, y)} for one of ``SHAPES``."""
    if not g.quests:
        return {}
    return star(g, grid) if shape == "star" else _on_line(g, shape, grid)
