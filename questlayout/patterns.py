"""Layout patterns. Each takes a Graph and returns {quest id: (x, y)}.

Every quest sits on a lattice, so positions stay on the grid and two quests
keep a gap between them. The start quest is at (0, 0), or for a centre-out
pattern the quest ``lint.centre_quest`` names. Add a pattern by
writing ``layout_<name>(graph, pitch, grid, gap)`` and registering it in ``PATTERNS``.
"""

from __future__ import annotations

import math
import random

from .flow import layout_flow
from .geometry import EPS, segment_hits_box, segments_cross
from .lint import MAX_HEIGHT, MAX_WIDTH, box_at, edge_blockers
from .shapes import SHAPES, draw as on_shape

REPAIR_PASSES = 16


def pitch_for(graph, grid, gap):
    biggest = max((q.size for q in graph.quests), default=1.0)
    return math.ceil(biggest / grid - 1e-9) * grid + gap


# ---------------------------------------------------------------- repair

def _score(graph, pos, qid, p, edges_by_q):
    """Line-throughs that involve qid (as an end or as the quest in the way) if it sat at p."""
    old = pos[qid]
    pos[qid] = p
    try:
        boxes = {i: box_at(graph, pos, i) for i in pos}
        total = 0
        for edge in edges_by_q[qid]:
            total += len(edge_blockers(pos, edge, boxes))
        my = boxes[qid]
        for edge in graph.edges():
            if qid in edge:
                continue
            if segment_hits_box(pos[edge[0]], pos[edge[1]], my):
                total += 1
        return total
    finally:
        pos[qid] = old


def repair(graph, pos, candidates):
    """Move quests that sit on a dependency line (or whose own line runs through
    another quest) to the nearby free cell that clears the most lines.

    ``candidates(qid, pos)`` returns free cells for qid, nearest first. Quests
    only ever move to cells the pattern offers, so the lattice, the overlap
    guarantee and the pattern's direction rule all hold.
    """
    edges_by_q = {q.id: [] for q in graph.quests}
    for e in graph.edges():
        edges_by_q[e[0]].append(e)
        edges_by_q[e[1]].append(e)
    for _ in range(REPAIR_PASSES):
        boxes = {i: box_at(graph, pos, i) for i in pos}
        offenders = []
        for e in graph.edges():
            for b in edge_blockers(pos, e, boxes):
                for n in (b, e[0], e[1]):
                    if n not in offenders:
                        offenders.append(n)
        if not offenders:
            return
        moved = False
        for qid in offenders:
            cur = _score(graph, pos, qid, pos[qid], edges_by_q)
            if cur == 0:
                continue
            best, best_p = cur, None
            for p in candidates(qid, pos):
                s = _score(graph, pos, qid, p, edges_by_q)
                if s < best:
                    best, best_p = s, p
                    if s == 0:
                        break
            if best_p is not None:
                pos[qid] = best_p
                moved = True
        if not moved:
            return


# ---------------------------------------------------------------- left to right

MAX_WIDEN = 6.0  # most extra space opened after one column to straighten a steep fan of lines
ORDER_TRIES = 40    # sibling orders tried when a layout still has crossings
SEARCH_CAPS = 2     # column caps whose sibling orders are tried, cleanest at the default order first
COLUMN_CAPS = (None, 10, 8, 6, 5)  # quests per column tried before the overflow moves to the next column (tiers)


def _ceil_grid(v, grid):
    return math.ceil(v / grid - 1e-9) * grid


def _layers(graph, cap=None):
    """Layer per quest: longest path from the start quests, so a quest is one column past its deepest dependency.

    Quests with no dependency move right to sit next to the first quest that needs them.
    With a column cap, a column holding more quests spills the quests with the most
    slack into the next column (tiers), not into one very tall column.
    """
    layer = graph.layers()
    order = graph.topo_order()
    for n in reversed(order):
        succs = graph.dag_succs(n)
        if succs and not graph.dag_preds(n):
            layer[n] = min(layer[s] for s in succs) - 1  # a start quest sits next to the first quest that needs it
    # tiers
    for _ in range(40):
        cols = {}
        for n in order:
            cols.setdefault(layer[n], []).append(n)
        over = [l for l, ns in cols.items() if cap and len(ns) > cap]
        if not over:
            break
        l = min(over)
        ns = cols[l]
        def slack(n):
            hi = min((layer[s] - 1 for s in graph.dag_succs(n)), default=10**6)
            return hi - l
        movable = [n for n in ns if slack(n) >= 1]
        movable.sort(key=lambda n: (-slack(n), -graph.by_id[n].index))
        moved = 0
        for n in movable[: len(ns) - cap]:
            layer[n] = l + 1
            moved += 1
        if not moved:
            break
        # pull dependents that now sit before their dependency
        for n in order:
            need = max((layer[d] + 1 for d in graph.dag_preds(n)), default=0)
            if layer[n] < need:
                layer[n] = need
    base = min(layer.values())
    return {n: l - base for n, l in layer.items()}


def _tree(graph, layer, seed=0):
    """Spanning forest: each quest hangs under the dependency in the nearest column to its own."""
    kids = {q.id: [] for q in graph.quests}
    roots = []
    for q in graph.quests:
        ps = graph.dag_preds(q.id)
        if ps:
            parent = max(ps, key=lambda d: (layer[d], -graph.by_id[d].index))
            kids[parent].append(q.id)
        else:
            roots.append(q.id)
    rng = random.Random(seed)
    for k in kids.values():
        k.sort(key=lambda c: graph.by_id[c].index)
        if seed:
            rng.shuffle(k)
    return kids, roots


def _pack(frames):
    """Offsets that stack subtree frames top to bottom, each as high as it fits.

    A frame is {column: (top row, bottom row)} relative to the subtree's own row. Two
    frames only keep clear of each other in columns they both use, so a short subtree
    tucks in beside a tall one instead of below it.
    """
    placed, offsets = {}, []
    for fr in frames:
        off = None
        for col, (lo, hi) in fr.items():
            if col in placed:
                need = placed[col][1] + 1 - lo
                off = need if off is None else max(off, need)
        off = 0 if off is None else off
        offsets.append(off)
        for col, (lo, hi) in fr.items():
            a, b = placed.get(col, (lo + off, hi + off))
            placed[col] = (min(a, lo + off), max(b, hi + off))
    return offsets, placed


def _place(graph, kids, layer, root):
    """Row of every quest under ``root`` (tidy tree: a parent sits level with the middle of its children)."""
    order, stack = [], [root]
    while stack:
        n = stack.pop()
        order.append(n)
        stack.extend(kids[n])
    rel = {}      # quest -> row relative to its parent's frame origin (set once the parent is placed)
    frame = {}
    for n in reversed(order):
        ks = kids[n]
        if not ks:
            frame[n] = {layer[n]: (0, 0)}
            continue
        offs, placed = _pack([frame[k] for k in ks])
        mid = (offs[0] + offs[-1]) // 2
        for k, o in zip(ks, offs):
            rel[k] = o - mid
        fr = {c: (lo - mid, hi - mid) for c, (lo, hi) in placed.items()}
        own = fr.get(layer[n])
        fr[layer[n]] = (min(0, own[0]), max(0, own[1])) if own else (0, 0)
        frame[n] = fr
    row = {root: 0}
    for n in order:
        for k in kids[n]:
            row[k] = row[n] + rel[k]
    return row, frame[root]


def _ltr(graph, grid, gap, cap, seed=0):
    layer = _layers(graph, cap)
    nlayers = max(layer.values()) + 1
    kids, roots = _tree(graph, layer, seed)
    root = graph.root()
    roots.sort(key=lambda r: (r != root, graph.by_id[r].index))
    # the start quest's tree first, then the others below it
    frames, rows = [], []
    for r in roots:
        row_r, fr = _place(graph, kids, layer, r)
        rows.append(row_r)
        frames.append(fr)
    offs, _ = _pack(frames)
    row = {}
    for off, row_r in zip(offs, rows):
        for n, v in row_r.items():
            row[n] = v + off
    base = row[root]

    def track(extent):
        """Centre coordinate of each index along one axis; extent[i] is the biggest quest there."""
        lo, hi = min(extent), max(extent)
        out, prev_c, prev_e = {}, None, None
        for i in range(lo, hi + 1):
            e = extent.get(i, 1.0)
            c = 0.0 if prev_c is None else _ceil_grid(prev_c + prev_e / 2.0 + gap + e / 2.0, grid)
            out[i] = c
            prev_c, prev_e = c, e
        return out

    col_ext = {l: 1.0 for l in range(nlayers)}
    row_ext = {}
    for q in graph.quests:
        col_ext[layer[q.id]] = max(col_ext[layer[q.id]], q.size)
        r = row[q.id] - base
        row_ext[r] = max(row_ext.get(r, 1.0), q.size)
    lo_r, hi_r = min(row_ext), max(row_ext)
    ext_rows = dict(row_ext)
    for r in range(lo_r - 24, hi_r + 25):
        ext_rows.setdefault(r, 1.0)
    ys = track(ext_rows)
    y0 = ys[0]
    ys = {r: v - y0 for r, v in ys.items()}
    rows_of = {q.id: row[q.id] - base for q in graph.quests}
    base_xs = track(col_ext)

    def build(widen):
        shift, acc = {}, 0.0
        for l in range(nlayers):
            shift[l] = acc
            acc += widen.get(l, 0.0)
        return {q.id: (base_xs[layer[q.id]] + shift[layer[q.id]], ys[rows_of[q.id]]) for q in graph.quests}

    def candidates(qid, p):
        x = pos[qid][0]
        r0 = rows_of[qid]
        taken = {pos[i] for i in pos if i != qid}
        out = []
        for step in range(1, 25):
            for sign in (1, -1):
                c = (x, ys.get(r0 + sign * step))
                if c[1] is not None and c not in taken:
                    out.append(c)
        return out

    # A tall fan of lines leaves a quest at a steep angle and clips its neighbours; open the gap
    # after that quest's column until nothing is clipped (at most MAX_WIDEN in total per column).
    widen = {}
    for _ in range(12):
        pos = build(widen)
        repair(graph, pos, candidates)
        boxes = {i: box_at(graph, pos, i) for i in pos}
        hits = [e for e in graph.edges() if edge_blockers(pos, e, boxes) and (e not in graph.back_edges)]
        if not hits:
            break
        grew = False
        for d, q in hits:
            l = layer[d]
            if widen.get(l, 0.0) < MAX_WIDEN:
                widen[l] = widen.get(l, 0.0) + 1.0
                grew = True
        if not grew:
            break
    return pos


# ---------------------------------------------------------------- centre out

def _ring_cells(r):
    cells = []
    for cx in range(-r, r + 1):
        for cy in range(-r, r + 1):
            if max(abs(cx), abs(cy)) == r:
                cells.append((cx, cy))
    return cells


def _angle_diff(a, b):
    d = abs(a - b) % (2 * math.pi)
    return min(d, 2 * math.pi - d)


def layout_rings(graph, pitch, grid=0.5, gap=0.5):
    """Square rings round the start quest, one ring per dependency step."""
    if not graph.quests:
        return {}
    root = graph.root()
    level = {}
    for n in graph.topo_order():
        if n == root:
            level[n] = 0
        else:
            level[n] = max([level[d] + 1 for d in graph.dag_preds(n)], default=1)
    nlev = max(level.values()) + 1
    members = [[] for _ in range(nlev)]
    for q in graph.quests:
        members[level[q.id]].append(q.id)
    radius = [0] * nlev
    for k in range(1, nlev):
        r = radius[k - 1] + 1
        while max(1, int(0.6 * 8 * r)) < len(members[k]):
            r += 1
        radius[k] = r

    cell, angle = {root: (0, 0)}, {}
    for k in range(1, nlev):
        ids = members[k]
        if not ids:
            continue
        pref, loose = {}, []
        for n in ids:
            angs = [angle[d] for d in graph.dag_preds(n) if d in angle]
            if angs:
                pref[n] = math.atan2(sum(math.sin(a) for a in angs), sum(math.cos(a) for a in angs))
            else:
                loose.append(n)
        for i, n in enumerate(loose):
            pref[n] = -math.pi / 2 + 2 * math.pi * (i + 0.5) / len(loose)
        free = sorted(_ring_cells(radius[k]))
        for n in sorted(ids, key=lambda n: (pref[n], graph.by_id[n].index)):
            best = min(free, key=lambda c: (_angle_diff(math.atan2(c[1], c[0]), pref[n]), c))
            free.remove(best)
            cell[n] = best
            angle[n] = math.atan2(best[1], best[0])

    pos = {n: (c[0] * pitch, c[1] * pitch) for n, c in cell.items()}

    def candidates(qid, p):
        cx, cy = pos[qid][0] / pitch, pos[qid][1] / pitch
        r = round(max(abs(cx), abs(cy)))
        if r == 0:
            return []
        taken = {(round(pos[i][0] / pitch), round(pos[i][1] / pitch)) for i in pos if i != qid}
        free = [c for c in _ring_cells(r) if c not in taken and c != (round(cx), round(cy))]
        free.sort(key=lambda c: ((c[0] - cx) ** 2 + (c[1] - cy) ** 2, c))
        return [(c[0] * pitch, c[1] * pitch) for c in free[:24]]

    repair(graph, pos, candidates)
    return pos


def _layout_score(graph, pos):
    """Lower is better: overlaps and lines through quests first, then crossings, long lines and an oversize
    chapter counted together (a crossing weighs one, each of the others two), then how far past the limits."""
    from .lint import MAX_HEIGHT, MAX_LINE, MAX_WIDTH, extent, find_crossings, find_line_through, find_long_lines, find_overlaps, find_size

    w, h = extent(graph, pos)
    bad = len(find_overlaps(graph, pos)) + len(find_line_through(graph, pos))
    defects = len(find_crossings(graph, pos)) + 2 * len(find_long_lines(graph, pos, MAX_LINE)) + 2 * len(find_size(graph, pos, MAX_WIDTH, MAX_HEIGHT))
    return (bad, defects, max(0.0, w - MAX_WIDTH) + max(0.0, h - MAX_HEIGHT), w * h)


def layout_ltr(graph, pitch, grid=0.5, gap=0.5):
    """Tidy-tree columns. Tries a few column caps (tiers for quests with many dependents) and keeps the cleanest."""
    if not graph.quests:
        return {}
    tried = []
    for i, cap in enumerate(COLUMN_CAPS):
        pos = _ltr(graph, grid, gap, cap)
        tried.append((_layout_score(graph, pos), i, pos, cap))
    tried.sort(key=lambda t: t[:2])
    best = tried[0]
    # Quests that depend on two branches draw a line across the tree; try other sibling orders to avoid crossings.
    # The cap that is cleanest at the default order is often not the cleanest once orders are tried, so search two.
    for _, _, _, cap in tried[:SEARCH_CAPS]:
        for seed in range(1, ORDER_TRIES + 1):
            if best[0][0] == 0 and best[0][1] == 0:
                break
            pos = _ltr(graph, grid, gap, cap, seed)
            s = _layout_score(graph, pos)
            if s < best[0]:
                best = (s, 0, pos, cap)
    pos = best[2]
    root = graph.root()
    ox, oy = pos[root]
    return {n: (x - ox, y - oy) for n, (x, y) in pos.items()}


# ---------------------------------------------------------------- centre out with branches

CENTRE_TURNS = 8        # turns of the whole layout tried (fractions of one branch's slice); the cleanest is kept
CENTRE_WINDOW = 3       # how many lattice steps round a quest's ideal spot are searched for a free one
CLUSTER_MIN = 3         # in the cluster pattern, a quest with this many leaf dependents gathers them round itself
MAX_CHILD_SPAN = math.pi  # widest fan a quest other than the centre quest spreads its branch over


def _spanning_tree(graph, root):
    """Tree from the centre quest. Each quest after it hangs under its deepest dependency (longest path, as ltr
    does), so it sits one step further out than every quest it needs. The rest (the quests before the centre,
    and side branches) hang under the nearest quest already in the tree they share a line with, so the entry
    quest ends up at the edge leading in; a quest with no line to the tree hangs under the centre quest."""
    idx = lambda n: graph.by_id[n].index
    kids = {q.id: [] for q in graph.quests}
    depth = {root: 0}

    def attach(n, parent):
        depth[n] = depth[parent] + 1
        kids[parent].append(n)

    after = graph.descendants(root)
    for n in graph.topo_order():
        if n in after:
            attach(n, max((d for d in graph.dag_preds(n) if d in depth), key=lambda d: (depth[d], -idx(d))))
    rest = sorted((q.id for q in graph.quests if q.id not in depth), key=idx)
    while rest:
        ring = {}
        for n in rest:
            near = [m for m in graph.preds[n] + graph.succs[n] if m in depth]
            if near:
                ring[n] = min(near, key=lambda m: (depth[m], idx(m)))
        if not ring:
            ring[rest[0]] = root
        for n, parent in ring.items():
            attach(n, parent)
        rest = [n for n in rest if n not in ring]
    for k in kids.values():
        k.sort(key=idx)
    return kids, depth


def _clusters(kids, on):
    """{quest: its leaf dependents} for quests with at least CLUSTER_MIN leaves (cluster pattern only)."""
    if not on:
        return {}
    out = {}
    for n, ks in kids.items():
        leaves = [k for k in ks if not kids[k]]
        if len(leaves) >= CLUSTER_MIN:
            out[n] = leaves
    return out


def _weights(kids, clusters, root):
    """Room a subtree needs round the circle: its leaf count, with a cluster counting as two."""
    w = {}
    order, stack = [], [root]
    while stack:
        n = stack.pop()
        order.append(n)
        stack.extend(kids[n])
    for n in reversed(order):
        gathered = set(clusters.get(n, ()))
        rest = [k for k in kids[n] if k not in gathered]
        w[n] = sum(w[k] for k in rest) + (2 if gathered else 0) or 1
    return w


def _slices(kids, weights, clusters, root, turn):
    """Angle slice (start, end) per quest: the centre quest's children share the circle by weight, and every
    quest's children share its slice, so branches keep to their own sector."""
    sl = {root: (turn, turn + 2 * math.pi)}
    stack = [root]
    while stack:
        n = stack.pop()
        a0, a1 = sl[n]
        if n != root and a1 - a0 > MAX_CHILD_SPAN:
            mid = (a0 + a1) / 2
            a0, a1 = mid - MAX_CHILD_SPAN / 2, mid + MAX_CHILD_SPAN / 2
        gathered = set(clusters.get(n, ()))
        ks = [k for k in kids[n] if k not in gathered]
        total = sum(weights[k] for k in ks) or 1
        a = a0
        for k in ks:
            b = a + (a1 - a0) * weights[k] / total
            sl[k] = (a, b)
            stack.append(k)
            a = b
    return sl


def _angle_in(a, lo, hi):
    """How far angle ``a`` lies outside the slice lo..hi (0 inside)."""
    mid = (lo + hi) / 2
    off = _angle_diff(a, mid)
    return max(0.0, off - (hi - lo) / 2)


def _centre(graph, grid, gap, cluster, turn_step, aspect):
    root = graph.hub()
    kids, depth = _spanning_tree(graph, root)
    clusters = _clusters(kids, cluster)
    gathered = {leaf: n for n, leaves in clusters.items() for leaf in leaves}
    weights = _weights(kids, clusters, root)
    first = [k for k in kids[root] if k not in gathered]
    turn = -math.pi / 2 + turn_step * 2 * math.pi / max(1, len(first)) / CENTRE_TURNS
    sl = _slices(kids, weights, clusters, root, turn)
    step = _ceil_grid(1.0 + gap, grid)  # lattice step: ordinary quests sit one gap apart

    # ring radius (in lattice steps) per depth, wide enough that the quests at that depth fit round it
    count = {}
    for n, d in depth.items():
        if n not in gathered:
            count[d] = count.get(d, 0) + 1
    radius = {0: 0.0}
    for d in range(1, max(depth.values(), default=0) + 1):
        need = count.get(d, 0) * 1.15 / (math.pi * (1 + aspect))
        radius[d] = max(radius[d - 1] + 1.0, need)

    pos, placed_edges = {}, []

    def fits(qid, p):
        s = graph.by_id[qid].size
        for m, (mx, my) in pos.items():
            sm = graph.by_id[m].size
            if max(abs(p[0] - mx), abs(p[1] - my)) - (s + sm) / 2 < gap - EPS:
                return False
        return True

    def norm(p):
        return math.hypot(p[0] / aspect, p[1])

    def boxes_with(qid, p):
        h = graph.by_id[qid].size / 2
        return (p[0] - h, p[1] - h, p[0] + h, p[1] + h)

    def cost(qid, p, parent, ideal, lo, hi, outward):
        c = math.dist(p, ideal) / step
        ang = math.atan2(p[1], p[0] / aspect)
        c += 2.0 * _angle_in(ang, lo, hi) * max(1.0, norm(p) / step)
        if parent is not None:
            if outward and norm(p) <= norm(pos[parent]) + EPS:
                c += 3.0
            for m, mp in pos.items():
                if m != parent and segment_hits_box(pos[parent], p, box_at(graph, pos, m)):
                    c += 6.0
            for a, b in placed_edges:
                if a != parent and b != parent and segments_cross(pos[a], pos[b], pos[parent], p):
                    c += 1.0
        me = boxes_with(qid, p)
        for a, b in placed_edges:
            if segment_hits_box(pos[a], pos[b], me):
                c += 6.0
        return c

    def place(qid, parent, ideal, lo, hi, outward, around=None, reach=CENTRE_WINDOW):
        cx, cy = round(ideal[0] / step), round(ideal[1] / step)
        if around is not None:
            cx, cy = round(around[0] / step), round(around[1] / step)
        r = reach
        while True:  # ends: a big enough window always has a free cell
            cells = [((cx + i) * step, (cy + j) * step) for i in range(-r, r + 1) for j in range(-r, r + 1)]
            free = [p for p in cells if fits(qid, p)]
            if free:
                pos[qid] = min(free, key=lambda p: (cost(qid, p, parent, ideal, lo, hi, outward), p))
                if parent is not None:
                    placed_edges.append((parent, qid))
                return
            r *= 2

    pos[root] = (0.0, 0.0)
    queue = [root]
    while queue:
        n = queue.pop(0)
        for k in kids[n]:
            if k in gathered:
                continue
            a0, a1 = sl[k]
            mid = (a0 + a1) / 2
            r = radius[depth[k]] * step
            ideal = (r * aspect * math.cos(mid), r * math.sin(mid))
            place(k, n, ideal, a0, a1, True)
            queue.append(k)
            leaves = clusters.get(k)
            if leaves:
                kx, ky = pos[k]
                ang = math.atan2(ky, kx / aspect) if (kx, ky) != (0.0, 0.0) else mid
                ideal_c = (kx + step * 1.5 * math.cos(ang), ky + step * 1.5 * math.sin(ang))
                for leaf in leaves:
                    place(leaf, k, ideal_c, a0, a1, False, around=(kx, ky), reach=2)
        if n == root and clusters.get(root):
            for leaf in clusters[root]:
                place(leaf, root, (step, 0.0), -math.pi, math.pi, False, around=(0.0, 0.0), reach=2)
    # lines the tree does not hold (a quest with two dependencies) can still clip a quest: move it a step or two
    def candidates(qid, p):
        x, y = pos[qid]
        if qid == root:
            return []
        out = []
        for i in range(-2, 3):
            for j in range(-2, 3):
                c = (x + i * step, y + j * step)
                if (i or j):
                    saved = pos.pop(qid)
                    ok = fits(qid, c)
                    pos[qid] = saved
                    if ok:
                        out.append(c)
        out.sort(key=lambda c: (math.dist(c, (x, y)), c))
        return out

    repair(graph, pos, candidates)
    return pos


def _layout_centre(graph, grid, gap, cluster):
    tried = []
    for aspect in (MAX_WIDTH / MAX_HEIGHT, 1.0):
        for t in range(CENTRE_TURNS):
            pos = _centre(graph, grid, gap, cluster, t, aspect)
            tried.append((_layout_score(graph, pos), len(tried), pos))
    return min(tried, key=lambda t: t[:2])[2]


def layout_centre(graph, pitch, grid=0.5, gap=0.5):
    """Hub (the quest with the most dependents) at 0, 0; its neighbours are branches spread round it by angle,
    and each branch's quests run outward in its own slice of the circle (stretched to the screen's shape), so
    branches do not cross. The quests before the hub form a branch of their own, entry quest at its far end."""
    if not graph.quests:
        return {}
    return _layout_centre(graph, grid, gap, cluster=False)


def layout_cluster(graph, pitch, grid=0.5, gap=0.5):
    """centre, but a quest with CLUSTER_MIN or more leaf dependents gathers them in a compact group round
    itself instead of fanning them out on the next ring."""
    if not graph.quests:
        return {}
    return _layout_centre(graph, grid, gap, cluster=True)


PATTERNS = {"flow": layout_flow, "ltr": layout_ltr, "centre": layout_centre, "cluster": layout_cluster, "rings": layout_rings}


HUB_MIN = 3        # a chapter is hub-shaped when its hub has at least this many dependents
HUB_SHARE = 0.25   # ... and they are at least this share of the chapter's other quests


def suggest_pattern(graph):
    """(pattern, why) from the chapter's shape: a hub-shaped chapter goes centre-out round its hub, a
    chain-shaped one stays left to right."""
    hub = graph.hub()
    if hub is None:
        return "ltr", "empty chapter"
    n, others = len(graph.dag_succs(hub)), len(graph.quests) - 1
    shape = f"hub {hub} has {n} of the {others} other quests as dependents"
    if n >= HUB_MIN and n >= HUB_SHARE * others:
        return "centre", f"hub-shaped: {shape}"
    return "ltr", f"chain-shaped: {shape}"


def layout(graph, pattern="ltr", grid=0.5, gap=0.5):
    if pattern in SHAPES:
        return on_shape(graph, pattern, grid)
    if pattern not in PATTERNS:
        raise ValueError(f"unknown pattern {pattern!r}; choose from {', '.join(PATTERNS)}")
    pitch = pitch_for(graph, grid, gap)
    return PATTERNS[pattern](graph, pitch, grid, gap)
