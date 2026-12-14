"""Tighten a template's layout: slide whole branches toward the middle while the layout rules still hold.

The patterns place quests on a fixed lattice (rings, columns), which leaves gaps a person sees at once: a cluster
hanging off a quest could sit one step closer and free a row. This pass tries, for each branch (a quest plus the
quests that can only be reached through it), moving it a few grid steps toward the middle of the chapter. A move is
kept only when it adds no overlap, blocked line, crossing or backwards line, and makes the chapter smaller (then its
lines shorter). Stops when nothing moves, or at the time budget.
"""
from __future__ import annotations

import math
import time

from .lint import extent, find_backwards, find_crossings, find_line_through, find_overlaps, find_too_close, line_length

GRID = 0.5
STEPS = (1, 2, 3, 4)          # how many grid steps a branch is tried at in each direction
MAX_PASSES = 8
BUDGET_S = 4.0


def branch(g, qid: str) -> set:
    """qid and every quest whose dependencies all lie inside the branch (so moving it drags nothing else along)."""
    inside = {qid}
    grew = True
    while grew:
        grew = False
        for d in g.descendants(qid) - inside:
            preds = g.dag_preds(d)
            if preds and all(p in inside for p in preds):
                inside.add(d)
                grew = True
    return inside


def _hard(g, pos, pattern, cheap_only=False):
    """(blocked/overlapping, crossings, backwards): none of these may get worse."""
    blocked = len(find_overlaps(g, pos)) + len(find_too_close(g, pos))
    if cheap_only:
        return (blocked,)
    blocked += len(find_line_through(g, pos))
    return (blocked, len(find_crossings(g, pos)), len(find_backwards(g, pos, pattern)))


def _soft(g, pos):
    w, h = extent(g, pos)
    length = sum(line_length(pos, e) for e in g.edges())
    cx = sum(p[0] for p in pos.values()) / len(pos)
    cy = sum(p[1] for p in pos.values()) / len(pos)
    spread = sum(math.hypot(p[0] - cx, p[1] - cy) for p in pos.values())
    return (round(w + h, 4), round(length, 4), round(spread, 4))


def compact(g, pos: dict, pattern: str, budget: float = BUDGET_S) -> dict:
    """Return a tightened copy of ``pos``; the input is not changed."""
    pos = {i: tuple(p) for i, p in pos.items()}
    n = len(pos)
    if n < 4:
        return pos
    groups = {q: branch(g, q) for q in pos}
    order = sorted((q for q in pos if len(groups[q]) < n), key=lambda q: -len(groups[q]))
    hard, soft = _hard(g, pos, pattern), _soft(g, pos)
    end = time.monotonic() + budget
    for _ in range(MAX_PASSES):
        moved = False
        for q in order:
            members = groups[q]
            xs, ys = [pos[i][0] for i in members], [pos[i][1] for i in members]
            gx, gy = sum(xs) / len(xs), sum(ys) / len(ys)
            bx0, by0 = min(p[0] for p in pos.values()), min(p[1] for p in pos.values())
            bx1, by1 = max(p[0] for p in pos.values()), max(p[1] for p in pos.values())
            mx, my = (bx0 + bx1) / 2, (by0 + by1) / 2
            sx = 0 if abs(mx - gx) < GRID else math.copysign(GRID, mx - gx)
            sy = 0 if abs(my - gy) < GRID else math.copysign(GRID, my - gy)
            for dx, dy in ((sx, sy), (sx, 0), (0, sy)):
                if not dx and not dy:
                    continue
                done = False
                for k in STEPS:
                    if time.monotonic() > end:
                        return pos
                    trial = dict(pos)
                    for i in members:
                        trial[i] = (pos[i][0] + dx * k, pos[i][1] + dy * k)
                    quick = _hard(g, trial, pattern, cheap_only=True)
                    if quick[0] > hard[0]:
                        continue
                    h2 = _hard(g, trial, pattern)
                    if any(a > b for a, b in zip(h2, hard)):
                        continue
                    s2 = _soft(g, trial)
                    if h2 < hard or s2 < soft:      # fewer problems, or no more and a tighter chapter
                        pos, hard, soft, moved, done = trial, h2, s2, True, True
                        break
                if done:
                    break
        if not moved:
            break
    return pos
