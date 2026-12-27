"""Plan a chapter's layout: run every template on a chapter, score it against the player's screen, pick the best."""
from __future__ import annotations

from dataclasses import dataclass, field

from .graph import Graph
from .lint import MAX_HEIGHT, MAX_WIDTH, DEFECTS, box_at, extent, lint, longest_line
from .patterns import PATTERNS, layout, suggest_pattern
from .shapes import shapes_for

PATTERN_INFO = {
    "flow": ("Auto", "Tries thousands of arrangements for one screen: nothing overlaps, few lines cross, and it reads left to right."),
    "ltr": ("Left to right", "Start on the left, each step one column to the right. Best for chains and tech trees."),
    "centre": ("Centre out", "Start in the middle; branches fan out around it. Best for a hub with many branches."),
    "cluster": ("Cluster", "Centre out, but a quest with several leaf quests gathers them in a tight group."),
    "rings": ("Rings", "Quests step out one square ring at a time from the middle."),
    "star": ("Star", "The busiest quest in the middle, every branch an arm of its own."),
    "ring": ("Ring", "The main line runs round a circle; side quests sit inside and outside it."),
    "gear": ("Gear", "A ring with teeth. Needs a very long main line."),
    "spiral": ("Spiral out", "The main line starts in the middle and winds outwards."),
    "spiral_in": ("Spiral in", "The main line starts outside and winds in to the last quest."),
    "snake": ("Snake", "The main line runs back and forth in rows. Best for long lines."),
    "wave": ("Wave", "The main line rises and falls from left to right."),
}


@dataclass
class Q:
    id: str
    x: float
    y: float
    size: float = 1.0
    deps: list = field(default_factory=list)
    index: int = 0


def graph_of(chapter: dict) -> Graph:
    """A Graph from Book.chapter() output (quests with id, x, y, size, dependencies)."""
    qs = [Q(q["id"], q["x"], q["y"], q.get("size") or 1.0, list(q.get("dependencies") or []), i)
          for i, q in enumerate(chapter["quests"])]
    return Graph(qs, chapter.get("autofocus_id"))


def _contained(g: Graph, pos: dict, centre: tuple, max_w: float, max_h: float) -> bool:
    """Is every quest inside the screen frame when the game centres the chapter on ``centre``?"""
    fx, fy = centre
    max_w, max_h = max_w + SLACK_W, max_h + SLACK_H     # the limits are the measured 28.5 x 19 screen rounded down
    x0, y0 = fx + CHAPTER_LIST / 2 - max_w / 2, fy - max_h / 2
    x1, y1 = x0 + max_w, y0 + max_h
    for i in pos:
        b = box_at(g, pos, i)
        if b[0] < x0 - 1e-6 or b[1] < y0 - 1e-6 or b[2] > x1 + 1e-6 or b[3] > y1 + 1e-6:
            return False
    return True


def pick_focus(g: Graph, pos: dict, max_w: float, max_h: float) -> tuple[str | None, bool]:
    """(quest to open the chapter centred on, everything visible?). None when the chapter is drawn round 0, 0: with no
    such quest the game opens on the middle of everything, and the background picture sits at 0, 0 too. Else keeps the chapter's own autofocus quest when the
    frame centred on it shows every quest; otherwise the quest nearest the middle of the chapter that does."""
    boxes = [box_at(g, pos, i) for i in pos]
    mx = (min((b[0] for b in boxes), default=0) + max((b[2] for b in boxes), default=0)) / 2
    my = (min((b[1] for b in boxes), default=0) + max((b[3] for b in boxes), default=0)) / 2
    if max(abs(mx), abs(my)) <= 0.5 and _contained(g, pos, (0.0, 0.0), max_w, max_h):
        return None, True
    if g.autofocus in pos and _contained(g, pos, pos[g.autofocus], max_w, max_h):
        return g.autofocus, True
    order = sorted(pos, key=lambda i: (pos[i][0] - mx) ** 2 + (pos[i][1] - my) ** 2)
    for i in order:
        if _contained(g, pos, pos[i], max_w, max_h):
            return i, True
    return (order[0] if order else None), False


def _score(g: Graph, pos: dict, pattern: str, max_w: float, max_h: float, own_focus: bool = False) -> dict:
    """``own_focus``: judge the chapter as the game opens it now (its autofocus quest, else the middle); otherwise
    as it would open once Pack Forge picks the focus quest."""
    findings = lint(g, pos, pattern, 0.5, max_w, max_h)
    count = {}
    for f in findings:
        count[f.kind] = count.get(f.kind, 0) + 1
    w, h = extent(g, pos)
    if own_focus:
        focus = g.autofocus if g.autofocus in pos else None
        shown = _contained(g, pos, frame_centre(g, pos), max_w, max_h)
    else:
        focus, shown = pick_focus(g, pos, max_w, max_h)
    return {
        "defects": sum(count.get(k, 0) for k in DEFECTS),
        "crossings": count.get("crossing", 0),
        "backwards": count.get("backwards", 0),
        "long_lines": count.get("long-line", 0),
        "width": round(w, 2), "height": round(h, 2),
        "longest_line": round(longest_line(g, pos), 2),
        "fits": shown,
        "focus": focus,
        "overflow": round(max(0.0, w - max_w) + max(0.0, h - max_h) + (0.0 if shown else 0.5), 2),
    }


def rank(s: dict):
    """Lower is better: fits the screen, then how far over it is, then blocked lines, crossings, long lines."""
    return (not s["fits"], s["overflow"], s["defects"], s["crossings"], s["long_lines"], s["longest_line"])


def offered(g: Graph) -> list[str]:
    """The templates worth showing for this chapter. Star replaces the older centre-out ones, which it tidies up."""
    return ["flow", "ltr", *shapes_for(g)] if g.quests else []


def auto_layout(chapter: dict, max_width: float = MAX_WIDTH, max_height: float = MAX_HEIGHT, shape: str | None = None) -> dict:
    """One chapter's drawing: ``shape`` when the chapter still suits it and it comes out clean, else Auto. Ready to save: {"pattern", "score", "split", "positions", "sigil", "autofocus"}.
    ``split`` is True when the best drawing found still has overlaps, crossed lines or quests off the screen."""
    g, used = graph_of(chapter), "flow"
    pos = layout(g, shape) if shape in shapes_for(g) else {}
    s = _score(g, pos, shape, max_width, max_height) if pos else None
    if s and not needs_split(s):
        used = shape
    else:
        pos = layout(g, "flow")
        s = _score(g, pos, "flow", max_width, max_height)
    g.autofocus = s["focus"]
    return {"pattern": used, "score": s, "split": needs_split(s), "positions": {i: list(p) for i, p in pos.items()},
            "sigil": list(sigil_centre(g, pos, max_width, max_height)), "autofocus": s["focus"]}


def needs_split(s: dict) -> bool:
    return bool(s["defects"] or s["crossings"] or not s["fits"])


def plan_chapter(chapter: dict, max_width: float = MAX_WIDTH, max_height: float = MAX_HEIGHT) -> dict:
    """Every plain template laid on this chapter, scored for a screen of ``max_width`` x ``max_height`` quest units.

    -> {"count", "screen", "current": score, "suggested", "why", "best", "templates": [{pattern, label, blurb,
    score, positions{id: [x, y]}}]}; templates are best first. Quest ids and dependencies never change, only x/y.
    """
    g = graph_of(chapter)
    if not g.quests:
        return {"count": 0, "screen": [max_width, max_height], "current": None, "suggested": None, "why": "empty chapter",
                "best": None, "templates": []}
    cur = {q.id: (q.x, q.y) for q in g.quests}
    out = []
    for name in PATTERNS:
        pos = layout(g, name)
        label, blurb = PATTERN_INFO[name]
        out.append({"pattern": name, "label": label, "blurb": blurb, "score": _score(g, pos, name, max_width, max_height),
                    "positions": {i: [p[0], p[1]] for i, p in pos.items()}})
    out.sort(key=lambda t: (rank(t["score"])[:5], t["pattern"] != "flow", rank(t["score"])))
    suggested, why = suggest_pattern(g)
    return {"count": len(g.quests), "screen": [max_width, max_height],
            "current": _score(g, cur, "ltr", max_width, max_height, own_focus=True),
            "suggested": suggested, "why": why, "best": out[0]["pattern"], "templates": out}


def auto_pick(plan: dict) -> dict | None:
    """The template Auto applies: the best-ranked one, but only when it beats the chapter as it is now."""
    if not plan["templates"]:
        return None
    best = plan["templates"][0]
    cur = plan["current"]
    return best if cur is None or rank(best["score"]) < rank(cur) else None


# The part of the quest panel the player sees when the game opens a chapter (see cp-verdant quest_layout_lib render.screen_frame).
CHAPTER_LIST = 4.3
SIGIL_SIZE, SIGIL_INSET, SNAP = 2.5, 0.5, 0.25
SLACK_W, SLACK_H = 0.5, 1.0   # what rounding down to whole units cost: 28.5 x 19 measured, 28 x 18 limit


def frame_centre(g: Graph, pos: dict) -> tuple[float, float]:
    """Where the game centres the chapter: the autofocus quest, else the middle of the box round every quest."""
    if g.autofocus in pos:
        return pos[g.autofocus]
    boxes = [box_at(g, pos, i) for i in pos]
    return ((min(b[0] for b in boxes) + max(b[2] for b in boxes)) / 2, (min(b[1] for b in boxes) + max(b[3] for b in boxes)) / 2)


def sigil_centre(g: Graph, pos: dict, max_w: float = MAX_WIDTH, max_h: float = MAX_HEIGHT) -> tuple[float, float]:
    """Centre of the sigil badge: SIGIL_INSET in from the top-left corner of the screen frame (chapter list pinned)."""
    fx, fy = frame_centre(g, pos)
    x0, y0 = fx + CHAPTER_LIST / 2 - max_w / 2, fy - max_h / 2
    snap = lambda v: round(v / SNAP) * SNAP + 0.0
    return snap(x0 + SIGIL_INSET + SIGIL_SIZE / 2), snap(y0 + SIGIL_INSET + SIGIL_SIZE / 2)
