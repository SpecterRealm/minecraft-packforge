"""Checks on one quest as it is being built (PF-74): what is wrong with the quest itself.

The checks that need the rest of the pack (taught before it is assigned, asked for too early, a repeat, can't be
traced) come from the ages map, per quest (tierboard/agemap.py); this module adds the ones about the quest alone.
Each problem is {kind, ...}; the page words it.
"""
from __future__ import annotations

from typing import Callable

FILTER_ITEMS = {"ftbfiltersystem:smart_filter"}
_NEEDS = {"advancement": "advancement", "kill": "entity", "stat": "stat", "dimension": "dimension",
          "biome": "biome", "structure": "structure", "observation": "to_observe"}
CHECKED = {"item", "checkmark"}                 # task types Pack Forge can check fully
PARTLY = {"advancement", "kill", "stat", "observation"}


def check(q: dict, *, in_pack: Callable[[str], bool], filter_readable: Callable[[str | None], bool],
          known: set[str], chapter: str) -> list[dict]:
    """q: the quest as plain JSON. in_pack(item) says whether the item exists; filter_readable(expr) whether Pack
    Forge can tell what a filter accepts; known: every quest id; chapter: its chapter, or "" for none yet."""
    out: list[dict] = []
    tasks = q.get("tasks") or []
    if not tasks:
        out.append({"kind": "no_tasks"})
    for n, t in enumerate(tasks, 1):
        ty = t.get("type", "")
        item = t.get("item") if isinstance(t.get("item"), dict) else None
        if ty == "item":
            iid = (item or {}).get("id") or ""
            if not iid:
                out.append({"kind": "empty_task", "task": n, "needs": "an item"})
            elif iid in FILTER_ITEMS:
                expr = ((item or {}).get("components") or {}).get("ftbfiltersystem:filter")
                if not expr:
                    out.append({"kind": "empty_task", "task": n, "needs": "a filter"})
                elif not filter_readable(expr):
                    out.append({"kind": "unreadable_filter", "task": n})
            elif not in_pack(iid):
                out.append({"kind": "not_in_pack", "task": n, "item": iid})
        elif ty in _NEEDS and not t.get(_NEEDS[ty]):
            what = _NEEDS[ty].replace("to_observe", "block")
            out.append({"kind": "empty_task", "task": n, "needs": ("an " if what[0] in "aeiou" else "a ") + what})
        if ty and ty not in CHECKED and ty not in PARTLY:
            out.append({"kind": "not_checked", "task": n, "type": ty})
    for r in q.get("rewards") or []:
        iid = (r.get("item") or {}).get("id") if isinstance(r.get("item"), dict) else None
        if r.get("type") == "item" and iid and not in_pack(iid):
            out.append({"kind": "not_in_pack", "reward": True, "item": iid})
    deps = q.get("dependencies") or []
    if q.get("id") in deps:
        out.append({"kind": "needs_itself"})
    for d in deps:
        if d != q.get("id") and d not in known:
            out.append({"kind": "needs_missing", "quest": d})
    if not chapter:
        out.append({"kind": "no_chapter"})
    return out
