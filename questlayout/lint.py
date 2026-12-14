"""Layout lint. Works on a graph plus a position map {quest id: (x, y)}.

``curves`` ({(dependency id, dependent id): drawn control points}, from curves.graph_curves) bends those lines;
the checks then follow the curve instead of the straight chord. Pass it only with the positions the file holds:
the control points are stored as absolute grid positions, so they mean nothing on a proposed layout.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .curves import edge_path
from .geometry import EPS, boxes_overlap, path_hits_box, paths_cross

KINDS = ("overlap", "too-close", "line-through", "crossing", "backwards", "oversize", "long-line", "off-grid", "cycle", "external-dependency")

# One screen of the quest panel, measured in game on 12 Dec 2026: a Prism window of 1920 x 1080 at GUI scale 2
# shows about 28.5 x 19 grid units (about 56 px per unit), rounded down to whole units. Re-measure at another window
# size or GUI scale and change these two; --max-width and --max-height override them for one run.
MAX_WIDTH = 28.0
MAX_HEIGHT = 18.0
# Longest dependency line: no spokes to far corners.
MAX_LINE = 15.0
# Smallest empty space between two quests' edges before they read as one blob in game (grid units).
MIN_GAP = 0.25

# Findings that make a chapter hard to read. The rest are information: backwards is allowed
# (chapters may fan out or use theme shapes), and external-dependency marks the chapter's entry.
DEFECTS = ("overlap", "too-close", "line-through", "oversize")
# Patterns that put one quest in the middle: --write makes it the chapter's autofocus quest so the game opens there.
CENTRE_OUT = ("centre", "cluster", "rings")
# Of those, the ones that centre on the hub (the quest with the most dependents); rings centres on the start quest.
HUB_CENTRED = ("centre", "cluster")


@dataclass
class Finding:
    kind: str
    ids: tuple
    message: str

    def as_dict(self):
        return {"kind": self.kind, "ids": list(self.ids), "message": self.message}


def box_at(graph, pos, qid):
    q = graph.by_id[qid]
    x, y = pos[qid]
    h = q.size / 2.0
    return (x - h, y - h, x + h, y + h)


def find_overlaps(graph, pos):
    out = []
    ids = [q.id for q in graph.quests]
    boxes = {i: box_at(graph, pos, i) for i in ids}
    ordered = sorted(ids, key=lambda i: boxes[i][0])
    for a_i, a in enumerate(ordered):
        for b in ordered[a_i + 1 :]:
            if boxes[b][0] >= boxes[a][2] - EPS:
                break
            if boxes_overlap(boxes[a], boxes[b]):
                out.append(Finding("overlap", (a, b), f"{a} and {b} overlap at ({pos[a][0]}, {pos[a][1]}) and ({pos[b][0]}, {pos[b][1]})"))
    return out


def find_too_close(graph, pos, min_gap=MIN_GAP):
    """Quests that don't overlap but whose edges are less than ``min_gap`` apart on both axes."""
    out = []
    ids = [q.id for q in graph.quests]
    boxes = {i: box_at(graph, pos, i) for i in ids}
    ordered = sorted(ids, key=lambda i: boxes[i][0])
    for a_i, a in enumerate(ordered):
        for b in ordered[a_i + 1 :]:
            if boxes[b][0] >= boxes[a][2] + min_gap - EPS:
                break
            A, B = boxes[a], boxes[b]
            if boxes_overlap(A, B):
                continue  # reported as overlap
            gx = max(A[0], B[0]) - min(A[2], B[2])
            gy = max(A[1], B[1]) - min(A[3], B[3])
            if gx < min_gap - EPS and gy < min_gap - EPS:
                gap = max(gx, gy, 0.0)
                out.append(Finding("too-close", (a, b), f"{a} and {b} are {gap:g} apart; minimum gap is {min_gap:g}"))
    return out


def edge_blockers(pos, edge, boxes, curves=None):
    """Quest ids whose box a dependency line passes through (the line's own ends excluded)."""
    d, q = edge
    path = edge_path(pos, edge, curves)
    return [i for i, b in boxes.items() if i != d and i != q and path_hits_box(path, b)]


def find_line_through(graph, pos, curves=None):
    boxes = {i: box_at(graph, pos, i) for i in pos}
    out = []
    for edge in graph.edges():
        for i in edge_blockers(pos, edge, boxes, curves):
            out.append(Finding("line-through", (edge[0], edge[1], i), f"line {edge[0]} -> {edge[1]} passes through {i}"))
    return out


def find_crossings(graph, pos, curves=None):
    edges = graph.edges()
    paths = {e: edge_path(pos, e, curves) for e in edges}
    out = []
    for i, (a, b) in enumerate(edges):
        for c, d in edges[i + 1 :]:
            if len({a, b, c, d}) < 4:
                continue
            if paths_cross(paths[(a, b)], paths[(c, d)]):
                out.append(Finding("crossing", (a, b, c, d), f"line {a} -> {b} crosses line {c} -> {d}"))
    return out


def ring_of(pos, center, qid):
    return max(abs(pos[qid][0] - center[0]), abs(pos[qid][1] - center[1]))


def centre_quest(graph, pattern):
    """The quest a centre-out pattern puts at 0, 0 (None for a pattern that is not centre-out)."""
    if pattern in HUB_CENTRED:
        return graph.hub()
    if pattern in CENTRE_OUT:
        return graph.root()
    return None


def find_backwards(graph, pos, pattern):
    out = []
    centre = centre_quest(graph, pattern)
    if pattern in CENTRE_OUT and centre is None:
        return out
    # the quests before the hub lead in towards it, so their lines run inwards by design
    inward = graph.ancestors(centre) | {centre} if pattern in HUB_CENTRED else set()
    for d, q in graph.edges():
        (dx, dy), (qx, qy) = pos[d], pos[q]
        if pattern in CENTRE_OUT:
            if q in inward:
                continue
            c = pos[centre]
            # rings steps out one square ring at a time; centre and cluster step out by straight-line distance
            far = ring_of if pattern == "rings" else (lambda p, c, i: math.dist(p[i], c))
            if far(pos, c, d) > far(pos, c, q) + EPS:
                out.append(Finding("backwards", (d, q), f"{q} sits closer to the centre than its dependency {d}"))
        else:
            ok = dx < qx - EPS or (abs(dx - qx) <= EPS and dy < qy - EPS)
            if not ok:
                out.append(Finding("backwards", (d, q), f"{q} is not right of (or below) its dependency {d}"))
    return out


def find_off_grid(graph, pos, grid):
    out = []
    for qid, (x, y) in pos.items():
        for axis, v in (("x", x), ("y", y)):
            r = v / grid
            if abs(r - round(r)) > 1e-6:
                out.append(Finding("off-grid", (qid,), f"{qid} {axis}={v} is not a multiple of {grid}"))
    return out


def extent(graph, pos, curves=None):
    """(width, height) of the box around every quest and every curve's control points (a curve stays inside them)."""
    if not pos:
        return 0.0, 0.0
    boxes = [box_at(graph, pos, i) for i in pos]
    boxes += [(x, y, x, y) for c in (curves or {}).values() for x, y in c]
    return (max(b[2] for b in boxes) - min(b[0] for b in boxes), max(b[3] for b in boxes) - min(b[1] for b in boxes))


def line_length(pos, edge, curves=None):
    path = edge_path(pos, edge, curves)
    return sum(math.dist(path[i], path[i + 1]) for i in range(len(path) - 1))


def longest_line(graph, pos, curves=None):
    return max((line_length(pos, e, curves) for e in graph.edges()), default=0.0)


def find_size(graph, pos, max_width, max_height, curves=None):
    w, h = extent(graph, pos, curves)
    if w > max_width + EPS or h > max_height + EPS:
        return [Finding("oversize", (), f"chapter is {w:g} wide and {h:g} high; limit is {max_width:g} by {max_height:g}")]
    return []


def find_long_lines(graph, pos, max_line, curves=None):
    out = []
    for e in graph.edges():
        n = line_length(pos, e, curves)
        if n > max_line + EPS:
            out.append(Finding("long-line", e, f"line {e[0]} -> {e[1]} is {n:.1f} long; limit is {max_line:g}"))
    return out


def lint(graph, pos, pattern="ltr", grid=0.5, max_width=MAX_WIDTH, max_height=MAX_HEIGHT, max_line=MAX_LINE, min_gap=MIN_GAP,
         curves=None):
    findings = []
    findings += find_overlaps(graph, pos)
    findings += find_too_close(graph, pos, min_gap)
    findings += find_line_through(graph, pos, curves)
    findings += find_crossings(graph, pos, curves)
    findings += find_backwards(graph, pos, pattern)
    findings += find_size(graph, pos, max_width, max_height, curves)
    findings += find_long_lines(graph, pos, max_line, curves)
    findings += find_off_grid(graph, pos, grid)
    for d, q in sorted(graph.back_edges):
        findings.append(Finding("cycle", (d, q), f"dependency cycle: {d} -> {q} closes a loop (ignored for layout)"))
    for q, d in graph.external:
        findings.append(Finding("external-dependency", (q, d), f"{q} depends on {d}, which is not in this chapter (no line is drawn)"))
    return findings


def summarise(findings):
    counts = {k: 0 for k in KINDS}
    for f in findings:
        counts[f.kind] += 1
    return counts
