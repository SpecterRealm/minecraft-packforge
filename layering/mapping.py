"""The burn-down list: items nobody has said how to make yet, and the hand-written answers.

``workspace/<pack>/sources.json`` holds what a person knows that the recipes do not say::

    {"ae2:quantum_entangled_singularity": {"how": "Throw a singularity and blow it up with tiny TNT",
                                           "needs": ["ae2:singularity", "ae2:tiny_tnt"]}}

An entry becomes a recipe that needs those items (or, with none, something found in the world), so the item and
everything built from it gets a depth. ``roots`` finds, for each item with no depth, the thing at the end of its
chain that cannot be made, so fixing one root frees every item waiting on it.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Iterable

from .depth import blocker, conditions_ok, ingredient_slots

WORLD = "packforge:world"            # stands for "found or done in the world"; it is raw


def load_sources(path: Path | None) -> dict[str, dict]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8")) if path else {}
    except (OSError, ValueError):
        return {}
    out = {}
    for item, v in (data.items() if isinstance(data, dict) else []):
        if isinstance(v, dict):
            needs = [n for n in v.get("needs", []) if isinstance(n, str) and n]
            out[item] = {"how": str(v.get("how", "")), "needs": needs}
    return out


def save_sources(path: Path, sources: dict[str, dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sources, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def source_recipes(sources: dict[str, dict]) -> list[dict]:
    return [{"type": "packforge:by_hand", "result": {"id": item},
             "ingredients": [{"item": n} for n in (s["needs"] or [WORLD])]} for item, s in sources.items()]


def usage_counts(recipes: Iterable[dict], item_tags: dict, mods: set | None = None) -> Counter:
    """How many recipes use each item as an ingredient (a tag slot counts once for each member)."""
    uses: Counter = Counter()
    for r in recipes:
        if not conditions_ok(r, item_tags, mods if mods is not None else {c.get("modid") for k in ("neoforge:conditions", "forge:conditions") for c in r.get(k, []) or [] if isinstance(c, dict)}):
            continue
        seen = set()
        for slot in ingredient_slots(r, item_tags):
            seen.update(slot)
        uses.update(seen)
    return uses


def roots(unreached: Iterable[str], by_out: dict, item_tags: dict, depth: dict, stations=None) -> dict[str, tuple[str, list[str]]]:
    """{item: (root, chain)}: the thing at the end of each item's chain that cannot be made."""
    out = {}
    for i in unreached:
        chain = blocker(i, by_out, item_tags, depth, stations)
        end = chain[-1] if chain[-1] else (chain[-2] if len(chain) > 1 else chain[0])
        out[i] = (end, [c for c in chain if c])
    return out
