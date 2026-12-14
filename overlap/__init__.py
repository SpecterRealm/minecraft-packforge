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
