"""The "flow" pattern: a whole-chapter search for a drawing that reads left to right and stays on one screen.

The other patterns follow a fixed shape, so a chapter with a long main line runs off the screen and one with a few
joins gets crossed lines. This one starts from the left-to-right tree folded into the screen, then moves quests, pairs
and whole branches about, keeping what lowers the cost: first no quest under another or under a line, then no crossed
lines, then on the screen, then short lines that run to the right. The search is seeded, so a chapter always gets the
same drawing.
"""
from __future__ import annotations

import math
import random

from .geometry import segment_hits_box, segments_cross

ROOMY = 4 / 3                    # 1.5 between quests becomes 2
GAP = 0.5                       # least empty space between two quests
STEP = 1.5                      # the lattice quests are moved on; half steps are used only by big quests
OVERLAP, THROUGH, CROSS = 400.0, 90.0, 60.0
OFF_SCREEN = 60.0               # per grid unit past the frame
BACK, FLAT = 3.0, 0.4           # a line that runs left, per unit; one that runs straight up or down
SLANT = 0.25                    # a line that is neither straight nor on the diagonal
CLEAR = 0.12                    # a line keeps this far from a quest it passes
BADGE = (-12.0, -9.0, -8.5, -5.5)   # the chapter's badge sits in this corner of the screen (plan.sigil_centre)


def _parts(g):
    """The chapter's separate trees: sets of quests joined by lines, biggest first."""
    left, out = {q.id for q in g.quests}, []
    while left:
        part, todo = set(), [min(left)]
        while todo:
            i = todo.pop()
            if i not in part:
                part.add(i)
                todo += g.preds[i] + g.succs[i]
        left -= part
        out.append(part)
    return sorted(out, key=lambda p: (-len(p), min(p)))


class _Board:
    """Positions with the cost of every quest and line kept up to date move by move."""

    reach_x, reach_y = (-1, 0, 1, 1, 1, 2), (-2, -1, 0, 0, 1, 2)     # where a quest is tried next to one it is joined to
    back_cost, flat_cost, slant_cost = BACK, FLAT, SLANT

    def line_cost(self, a, b, p, q) -> float:
        """What a line's direction costs, on top of its length. A shape with another idea of forward changes this."""
        return 0.0

    def __init__(self, g, pos, width, height):
        self.ids = [q.id for q in g.quests]
        self.half = {q.id: q.size / 2.0 for q in g.quests}
        self.edges = [e for e in g.edges()]
        self.at = {i: [] for i in self.ids}
        for n, (a, b) in enumerate(self.edges):
            self.at[a].append(n)
            self.at[b].append(n)
        self.back = set(g.back_edges)
        self.pos = dict(pos)
        self.w, self.h = width / 2.0, height / 2.0
        self.pull = 0.02 if len(_parts(g)) < 2 else 0.4      # several separate trees: keep them together

    def _box(self, i, pad=CLEAR):
        x, y = self.pos[i]
        r = self.half[i] + pad
        return (x - r, y - r, x + r, y + r)

    def cost_of(self, group) -> float:
        """Everything the quests in ``group`` take part in, each clash counted once."""
        pos, half, edges = self.pos, self.half, self.edges
        total = 0.0
        mine = set()
        order = sorted(group)               # sums must not depend on set order, or the same seed gives another drawing
        for i in order:
            x, y = pos[i]
            r = half[i]
            ox, oy = max(0.0, abs(x) + r - self.w), max(0.0, abs(y) + r - self.h)
            if ox or oy:
                total += OFF_SCREEN * (ox + oy)
            total += self.pull * (abs(x) * 0.7 + abs(y))
            if x - r < BADGE[2] and y - r < BADGE[3]:
                total += OVERLAP
            for j in self.ids:
                if j == i or (j in group and j < i):
                    continue
                need = r + half[j] + GAP - 1e-6
                if abs(pos[j][0] - x) < need and abs(pos[j][1] - y) < need:
                    total += OVERLAP
            mine.update(self.at[i])
        boxes = {j: self._box(j) for j in self.ids}
        for n in mine:
            a, b = edges[n]
            p, q = pos[a], pos[b]
            dx, dy = q[0] - p[0], q[1] - p[1]
            length = math.hypot(dx, dy)
            total += length + 0.05 * length * length
            if (a, b) not in self.back:
                if dx < -1e-6:
                    total += self.back_cost * min(-dx, 4.0) + self.back_cost
                elif dx < 1e-6:
                    total += self.flat_cost
            if dx and dy and abs(abs(dx) - abs(dy)) > 1e-6:
                total += self.slant_cost
            total += self.line_cost(a, b, p, q)
            lo_x, hi_x, lo_y, hi_y = min(p[0], q[0]), max(p[0], q[0]), min(p[1], q[1]), max(p[1], q[1])
            for j, bx in boxes.items():
                if j == a or j == b or bx[0] > hi_x or bx[2] < lo_x or bx[1] > hi_y or bx[3] < lo_y:
                    continue
                if segment_hits_box(p, q, bx):
                    total += THROUGH
            for m, (c, d) in enumerate(edges):
                if m == n or (m in mine and m < n) or c in (a, b) or d in (a, b):
                    continue
                r1, r2 = pos[c], pos[d]
                if min(r1[0], r2[0]) > hi_x or max(r1[0], r2[0]) < lo_x or min(r1[1], r2[1]) > hi_y or max(r1[1], r2[1]) < lo_y:
                    continue
                if segments_cross(p, q, r1, r2):
                    total += CROSS
        for i in order:                                  # lines of others that run under these quests
            bx = boxes[i]
            for m, (c, d) in enumerate(edges):
                if m in mine:
                    continue
                r1, r2 = pos[c], pos[d]
                if bx[0] > max(r1[0], r2[0]) or bx[2] < min(r1[0], r2[0]) or bx[1] > max(r1[1], r2[1]) or bx[3] < min(r1[1], r2[1]):
                    continue
                if segment_hits_box(r1, r2, bx):
                    total += THROUGH
        return total

    def total(self) -> float:
        return self.cost_of(set(self.ids))


def _snap(v):
    return round(v / STEP) * STEP


def _start(g, base, width, height, fold):
    """The left-to-right tree squeezed into the frame: columns past the right edge fold back under the first ones."""
    xs = sorted({p[0] for p in base.values()})
    ys = [p[1] for p in base.values()]
    cols = {x: n for n, x in enumerate(xs)}
    per = max(1, int(width // STEP))
    lo, hi = min(ys), max(ys)
    span = max(hi - lo, 1e-6)
    room = height - 2
    out = {}
    for i, (x, y) in base.items():
        n = cols[x]
        band, c = divmod(n, per)
        bands = (len(xs) - 1) // per + 1
        if fold and band % 2:
            c = per - 1 - c
        each = room / bands
        yy = -room / 2 + band * each + (y - lo) / span * min(span, each - 1)
        out[i] = (_snap((c - (min(per, len(xs)) - 1) / 2) * STEP), _snap(yy))
    return out


def _branches(g):
    from .compact import branch
    return {q.id: tuple(sorted(branch(g, q.id))) for q in g.quests}


def _search(g, start, width, height, seed, moves, groups, board=_Board, fixed=frozenset(), step=STEP):
    """``fixed`` quests keep their place: a shape pins its main line and lets the rest find room round it."""
    rng = random.Random(seed)
    b = board(g, start, width, height)
    ids = [i for i in b.ids if i not in fixed]
    if not ids:
        return b.total(), dict(b.pos)
    near = {i: [e for n in b.at[i] for e in b.edges[n] if e != i] for i in ids}
    cost = b.total()
    best, best_pos = cost, dict(b.pos)
    hot, cold = 14.0, 0.15
    for k in range(moves):
        t = hot * (cold / hot) ** (k / moves)
        r = rng.random()
        i = rng.choice(ids)
        new = {}
        if r < 0.55:
            if near[i] and rng.random() < 0.7:
                ax, ay = b.pos[rng.choice(near[i])]
                new[i] = (ax + rng.choice(b.reach_x) * step, ay + rng.choice(b.reach_y) * step)
            else:
                x, y = b.pos[i]
                new[i] = (x + rng.randint(-2, 2) * step, y + rng.randint(-2, 2) * step)
        elif r < 0.7:
            j = rng.choice(ids)
            if i == j:
                continue
            new = {i: b.pos[j], j: b.pos[i]}
        else:
            grp = groups[i]
            if len(grp) == len(b.ids) or (fixed and not fixed.isdisjoint(grp)):
                continue
            if r < 0.9:
                dx, dy = rng.randint(-3, 3) * step, rng.randint(-3, 3) * step
                new = {j: (b.pos[j][0] + dx, b.pos[j][1] + dy) for j in grp}
            else:
                y0 = b.pos[i][1]
                new = {j: (b.pos[j][0], 2 * y0 - b.pos[j][1]) for j in grp}
        if all(b.pos[j] == p for j, p in new.items()):
            continue
        grp = set(new)
        was = b.cost_of(grp)
        old = {j: b.pos[j] for j in new}
        b.pos.update(new)
        d = b.cost_of(grp) - was
        if d <= 0 or rng.random() < math.exp(-d / t):
            cost += d
            if cost < best - 1e-9:
                best, best_pos = cost, dict(b.pos)
        else:
            b.pos.update(old)
    return best, best_pos


def _clashes(graph, pos, width, height) -> int:
    """Quests on each other or off the frame, lines under quests, and crossed lines: what no drawing should have."""
    from .lint import DEFECTS, lint
    bad = sum(1 for f in lint(graph, pos, "flow", 0.5, width, height) if f.kind in (*DEFECTS, "crossing"))
    in_badge = sum(1 for q in graph.quests if pos[q.id][0] - q.size / 2 < BADGE[2] and pos[q.id][1] - q.size / 2 < BADGE[3])
    out = sum(1 for q in graph.quests if abs(pos[q.id][0]) + q.size / 2 > width / 2 + 0.3 or abs(pos[q.id][1]) + q.size / 2 > height / 2 + 0.3)
    return bad + in_badge + out


def _roomier(graph, pos, width, height, grid):
    """The same drawing with a third more space between quests, when the screen has room for it."""
    x0, y0 = next(iter(pos.values()))                   # measured from a quest, so every place stays on the grid
    wide = _middle(graph, {i: ((x - x0) * ROOMY, (y - y0) * ROOMY) for i, (x, y) in pos.items()}, grid)
    return wide if _clashes(graph, wide, width - 2, height - 2) <= _clashes(graph, pos, width, height) else pos


def layout_flow(graph, pitch, grid=0.5, gap=0.5, width=24.0, height=17.0, tries=3, most=7, moves=None):
    """``tries`` searches, and up to ``most`` while the best drawing still has a clash."""
    from .patterns import _ltr
    if not graph.quests:
        return {}
    alone = [q for q in graph.quests if not graph.preds[q.id] and not graph.succs[q.id]]
    if alone:                                           # no lines to show where they go: a row of their own
        return _with_row(graph, alone, pitch, grid, gap, width, height, tries, most, moves)
    n = len(graph.quests)
    base = _ltr(graph, grid, gap, 8)
    groups = _branches(graph)
    moves = moves or min(30000, 500 * n)
    best = None
    for s in range(most):
        if s >= tries and best[0][0] == 0:
            break
        cost, pos = _search(graph, _start(graph, base, width, height, s % 2 == 0), width, height, s + 1, moves, groups)
        pos = _middle(graph, pos, grid)
        key = (_clashes(graph, pos, width, height), cost)
        if best is None or key < best[0]:
            best = (key, pos)
    return _roomier(graph, best[1], width, height, grid)


def _with_row(graph, alone, pitch, grid, gap, width, height, tries, most, moves):
    from .graph import Graph
    ids = {q.id for q in alone}
    big = max(q.size for q in alone)
    step = math.ceil((big + 1.0) / grid) * grid
    per = max(1, int((width - big) // step) + 1)
    rows = [alone[k:k + per] for k in range(0, len(alone), per)]
    rest = [q for q in graph.quests if q.id not in ids]
    pos = layout_flow(Graph(rest), pitch, grid, gap, width, height - 2 * step * len(rows), tries, most, moves) if rest else {}
    size = {q.id: q.size for q in graph.quests}
    y = max((p[1] + size[i] / 2 for i, p in pos.items()), default=-step) + 1.0 + big / 2
    for r in rows:
        for k, q in enumerate(r):
            pos[q.id] = (round((k - (len(r) - 1) / 2) * step / grid) * grid, math.ceil(y / grid) * grid)
        y += step
    return _middle(graph, pos, grid)


def _middle(graph, pos, grid):
    """Shift the drawing so its middle is at 0, 0, on the grid."""
    half = {q.id: q.size / 2.0 for q in graph.quests}
    cx = (min(p[0] - half[i] for i, p in pos.items()) + max(p[0] + half[i] for i, p in pos.items())) / 2
    cy = (min(p[1] - half[i] for i, p in pos.items()) + max(p[1] + half[i] for i, p in pos.items())) / 2
    cx, cy = round(cx / grid) * grid, round(cy / grid) * grid
    snap = lambda v: round(v / grid) * grid + 0.0
    return {i: (snap(p[0] - cx), snap(p[1] - cy)) for i, p in pos.items()}
