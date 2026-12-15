"""Overlap: which items more than one mod can make, and what each mod makes that no other mod does.

A route to an item is owned by the mod whose machine or recipe type makes it (a vanilla crafting recipe is owned by the mod
that wrote the recipe). Pure functions over the pack's recipes."""
from __future__ import annotations

from collections import Counter, defaultdict

BASE = {"minecraft", "kubejs"}


def owner(rid: str, rtype: str) -> str:
    ns, colon, _ = (rtype or "").partition(":")
    if colon and ns != "minecraft":
        return ns
    return rid.partition(":")[0] or "minecraft"


def routes(recipes: dict, results_of) -> dict[str, Counter]:
    """{item: Counter({owner: how many recipes})}. ``results_of(recipe)`` returns the item ids a recipe makes."""
    out: dict[str, Counter] = defaultdict(Counter)
    for rid, r in recipes.items():
        own = owner(rid, r.get("type", ""))
        for item in results_of(r):
            out[item][own] += 1
    return out


def shared(rt: dict[str, Counter], skip: set[str] = frozenset()) -> list[dict]:
    """Items with routes from two or more owners (ignoring ``skip`` owners), the most contested first."""
    rows = []
    for item, c in rt.items():
        owners = {o: n for o, n in c.items() if o not in skip}
        if len(owners) >= 2:
            rows.append({"item": item, "owners": dict(sorted(owners.items(), key=lambda t: -t[1])), "n": len(owners)})
    rows.sort(key=lambda r: (-r["n"], r["item"]))
    return rows


def coverage(rt: dict[str, Counter], skip: set[str] = frozenset(), sample: int = 6) -> list[dict]:
    """Per owner: items it makes that nobody else does, items others also make, and who it overlaps with most."""
    only: dict[str, list[str]] = defaultdict(list)
    both: dict[str, list[str]] = defaultdict(list)
    rivals: dict[str, Counter] = defaultdict(Counter)
    for item, c in rt.items():
        owners = [o for o in c if o not in skip]
        for o in owners:
            if len(owners) == 1:
                only[o].append(item)
            else:
                both[o].append(item)
                for p in owners:
                    if p != o:
                        rivals[o][p] += 1
    rows = []
    for o in set(only) | set(both):
        a, b = len(only[o]), len(both[o])
        rows.append({"mod": o, "only": a, "shared": b, "pct_shared": round(100 * b / (a + b)) if a + b else 0,
                     "rivals": rivals[o].most_common(4), "only_sample": sorted(only[o])[:sample], "shared_sample": sorted(both[o])[:sample]})
    rows.sort(key=lambda r: (-r["pct_shared"], -r["shared"], r["mod"]))
    return rows


def depths(recipes: dict, results_of, depth_of) -> dict[str, dict[str, int]]:
    """{item: {owner: earliest layer at which that owner can make it}}. ``depth_of(recipe)`` is a layer number or None (unknown)."""
    out: dict[str, dict[str, int]] = defaultdict(dict)
    for rid, r in recipes.items():
        d = depth_of(r)
        if d is None:
            continue
        own = owner(rid, r.get("type", ""))
        for item in results_of(r):
            if own not in out[item] or d < out[item][own]:
                out[item][own] = d
    return out


def spread(layers: dict[str, int]) -> int | None:
    """Layers between the earliest and latest route; None when fewer than two are known."""
    v = list(layers.values())
    return max(v) - min(v) if len(v) >= 2 else None


def tier_name(layer: int | None, tiers: list[dict]) -> str:
    """The first tier whose layer range holds ``layer``. ``tiers``: [{name, layer_range}]."""
    if layer is None:
        return ""
    for t in tiers:
        r = t.get("layer_range")
        if r and r[0] <= layer <= r[1]:
            return t["name"]
    return ""


TIME_KEYS = ("processing_time", "processingTime", "duration", "time", "cookingtime")
COST_KEYS = {"eu": "EU", "energy": "energy", "mana": "mana", "sourceCost": "source", "mercuryFlux": "mercury", "vis": "vis"}
OUT_PREFIX = ("result", "output", "product", "byproduct", "main_output", "secondary")


def outputs(recipe: dict):
    """(item, count, chance, byproduct) for each thing a recipe makes."""
    def entry(v, by):
        if isinstance(v, str):
            yield v, 1, 1.0, by
        elif isinstance(v, dict):
            item = v.get("id") or v.get("item") or v.get("name")
            if isinstance(item, str) and ":" in item:
                yield item, v.get("count") or 1, v.get("chance", 1.0) if isinstance(v.get("chance", 1.0), (int, float)) else 1.0, by
            else:
                for k in ("items", "results", "outputs"):
                    if k in v:
                        yield from entry(v[k], by)
        elif isinstance(v, list):
            for x in v:
                yield from entry(x, by)
    for k, v in recipe.items():
        if k.lower().startswith(OUT_PREFIX):
            yield from entry(v, k.lower().startswith(("byproduct", "secondary")))


def _num(recipe: dict, keys) -> int | float | None:
    for k in keys:
        v = recipe.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
            return v
    return None


def details(recipes: dict) -> dict[str, dict[str, dict]]:
    """{item: {owner: {n, main, count, ticks, cost}}} using each owner's best route: a real source (not a chance or byproduct) first,
    then the quickest. ``ticks`` is None when the recipe states no time; ``cost`` is {label: amount}."""
    out: dict[str, dict[str, dict]] = defaultdict(dict)
    for rid, r in recipes.items():
        own = owner(rid, r.get("type", ""))
        ticks = _num(r, TIME_KEYS)
        cost = {lab: r[k] for k, lab in COST_KEYS.items() if isinstance(r.get(k), (int, float)) and r[k] > 0}
        speed = r.get("speed") if str(r.get("type", "")).endswith("blockgen") else None
        for item, count, chance, by in outputs(r):
            main = chance >= 1.0 and not by
            cur = out[item].get(own)
            row = {"n": 1, "main": main, "count": count, "ticks": ticks, "cost": cost,
                   "per_s": round(speed * count, 2) if isinstance(speed, (int, float)) else None}
            if cur is None:
                out[item][own] = row
                continue
            n = cur["n"] + 1
            better = (main and not cur["main"]) or (main == cur["main"] and ticks is not None and (cur["ticks"] is None or ticks < cur["ticks"]))
            if better:
                out[item][own] = {**row, "n": n}
            else:
                cur["n"] = n
    return out
