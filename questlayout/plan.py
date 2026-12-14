"""Plan a chapter's layout: run every template on a chapter, score it against the player's screen, pick the best."""
from __future__ import annotations

from dataclasses import dataclass, field

from .graph import Graph
from .lint import MAX_HEIGHT, MAX_WIDTH, DEFECTS, extent, lint, longest_line
from .patterns import PATTERNS, layout, suggest_pattern

PATTERN_INFO = {
    "ltr": ("Left to right", "Start on the left, each step one column to the right. Best for chains and tech trees."),
    "centre": ("Centre out", "Start in the middle; branches fan out around it. Best for a hub with many branches."),
    "cluster": ("Cluster", "Centre out, but a quest with several leaf quests gathers them in a tight group."),
    "rings": ("Rings", "Quests step out one square ring at a time from the middle."),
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


def _score(g: Graph, pos: dict, pattern: str, max_w: float, max_h: float) -> dict:
    findings = lint(g, pos, pattern, 0.5, max_w, max_h)
    count = {}
    for f in findings:
        count[f.kind] = count.get(f.kind, 0) + 1
    w, h = extent(g, pos)
    return {
        "defects": sum(count.get(k, 0) for k in DEFECTS),
        "crossings": count.get("crossing", 0),
        "backwards": count.get("backwards", 0),
        "long_lines": count.get("long-line", 0),
        "width": round(w, 2), "height": round(h, 2),
        "longest_line": round(longest_line(g, pos), 2),
        "fits": w <= max_w + 1e-6 and h <= max_h + 1e-6,
    }


def _rank(s: dict):
    return (not s["fits"], s["defects"], s["crossings"], s["long_lines"], s["longest_line"])


def plan_chapter(chapter: dict, max_width: float = MAX_WIDTH, max_height: float = MAX_HEIGHT) -> dict:
    """Every template laid on this chapter, scored for a screen of ``max_width`` x ``max_height`` quest units.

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
    out.sort(key=lambda t: _rank(t["score"]))
    suggested, why = suggest_pattern(g)
    return {"count": len(g.quests), "screen": [max_width, max_height],
            "current": _score(g, cur, "ltr", max_width, max_height),
            "suggested": suggested, "why": why, "best": out[0]["pattern"], "templates": out}


def auto_pick(plan: dict) -> dict | None:
    """The template Auto applies: the best one that fits the screen (else the least bad)."""
    return plan["templates"][0] if plan["templates"] else None
