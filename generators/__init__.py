"""Cobblegen Galore block generators: items per second for each tier and recipe, and what each tier costs.

Per cycle (every tickRate ticks, default 20) a generator makes floor(result count x tier modifier x recipe speed) items, up to
one stack. Tier modifiers come from the game mod's generators.json; recipes from the pack's data.
"""
from __future__ import annotations

import json
from collections import Counter
from math import floor
from pathlib import Path

TYPE = "cobblegengalore:blockgen"
STACK = 64


def _block(x) -> str:
    return (x.get("Name") or x.get("name") or "") if isinstance(x, dict) else str(x or "")


def crafting_cost(recipe: dict) -> list[dict]:
    """Ingredients of a shaped or shapeless crafting recipe as [{"what", "count"}] (tags shown with #)."""
    def label(i):
        return ("#" + i["tag"]) if isinstance(i, dict) and "tag" in i else (i.get("item", "?") if isinstance(i, dict) else str(i))
    c: Counter = Counter()
    if "pattern" in recipe:
        keys = recipe.get("key", {})
        for ch in "".join(recipe["pattern"]):
            if ch in keys:
                c[label(keys[ch])] += 1
    else:
        for i in recipe.get("ingredients", []):
            c[label(i)] += 1
    return [{"what": w, "count": n} for w, n in c.most_common()]


def load_tiers(path: Path) -> tuple[int, list[dict]]:
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8")).get("data", {})
    except (OSError, ValueError):
        return 20, []
    return int(d.get("tickRate") or 20), sorted(d.get("tiers", []), key=lambda t: t["modifier"])


def build(recipes: dict, tiers: list[dict], tick_rate: int = 20, emc: dict | None = None) -> dict:
    emc = emc or {}
    by_result = {}
    for rid, r in recipes.items():
        res = r.get("result")
        rid_out = res.get("id") if isinstance(res, dict) else None
        if rid_out and str(r.get("type", "")).endswith(("crafting_shaped", "crafting_shapeless")):
            by_result.setdefault(rid_out, r)
    cols = [{"id": t["id"], "modifier": t["modifier"], "emc": emc.get(t["id"]), "cost": crafting_cost(by_result.get(t["id"], {}))} for t in tiers]
    per_sec = 20 / max(tick_rate, 1)
    rows = []
    for rid, r in recipes.items():
        if r.get("type") != TYPE:
            continue
        res = r.get("result") or {}
        count = int(res.get("count", 1)) if isinstance(res, dict) else 1
        speed = float(r.get("speed", 1) or 1)
        rates = [min(floor(count * t["modifier"] * speed), STACK) * per_sec for t in tiers]
        needs = [b for b in (_block(r.get("left")), _block(r.get("modifier")), _block(r.get("right"))) if b]
        rows.append({"id": rid, "result": res.get("id", "?") if isinstance(res, dict) else "?", "count": count, "speed": speed,
                     "needs": needs, "rates": rates})
    rows.sort(key=lambda x: x["result"])
    return {"tick_rate": tick_rate, "tiers": cols, "rows": rows}
