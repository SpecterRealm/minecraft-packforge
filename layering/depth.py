"""Processing depth of every item: raw materials are depth 0, and an item is one step deeper than the deepest
ingredient of its easiest recipe.

Any recipe type counts as a step (crafting, smelting, a sieve, a crusher, a press), because what matters for placing
things is how many times the player has to process something before they hold it. A recipe slot that accepts several
items (a tag, or a list) is met by whichever alternative is shallowest. Fluids are tracked like items ("fluid:minecraft:water"); recipe parameters that are not items (a sieve mesh,
a heat level) are ignored for now.
"""
from __future__ import annotations

from typing import Any, Iterable

from analysis.graph import LIST_SLOT_KEYS, ONE_SLOT_KEYS, OUTPUT_KEYS

_ONE_SLOT = ONE_SLOT_KEYS + ("material", "catalyst")
_FLUID_OUTPUT_KEYS = ("fluid_result", "fluid_results", "output_fluid", "fluid_output")


def _slot(x: Any, item_tags: dict) -> list[str] | None:
    """The items that can fill one slot, [] if none can, None for a slot that is not an item (a fluid)."""
    if isinstance(x, str):
        return [x]
    if isinstance(x, list):                              # alternatives for one slot
        alts: list[str] = []
        for e in x:
            got = _slot(e, item_tags)
            if got:
                alts.extend(got)
        return alts
    if isinstance(x, dict):
        if isinstance(x.get("fluid"), str):            # a fluid is tracked like an item, as "fluid:<id>"
            return ["fluid:" + x["fluid"]]
        if "fluid_tag" in x or "fluid" in x:
            return None
        if "item" in x:
            return [x["item"]]
        if "tag" in x:
            return list(item_tags.get(x["tag"].lstrip("#"), []))
        if isinstance(x.get("items"), list):
            return [i for i in x["items"] if isinstance(i, str)]
        if "ingredient" in x:
            return _slot(x["ingredient"], item_tags)
        return None                                      # a shape we do not know: ignore it rather than block the recipe
    return []


def ingredient_slots(recipe: dict, item_tags: dict) -> list[list[str]]:
    """The recipe's ingredient slots, each the list of items that can fill it. An empty list means no item can."""
    out: list[list[str]] = []

    def add(x):
        got = _slot(x, item_tags)
        if got is not None:
            out.append(got)
    for k in LIST_SLOT_KEYS:
        v = recipe.get(k)
        if isinstance(v, list):
            for e in v:
                add(e)
        elif isinstance(v, dict) and not any(x in v for x in ("item", "tag", "items", "fluid", "fluid_tag", "ingredient")):
            for e in v.values():                          # named slots, as in AE2's inscriber (top, middle, bottom)
                add(e)
        elif v is not None:
            add(v)
    for k in _ONE_SLOT:
        if recipe.get(k) not in (None, [], {}):          # "cast": [] asks for nothing
            add(recipe[k])
    if isinstance(recipe.get("key"), dict):             # a shaped recipe: one slot per pattern letter
        for v in recipe["key"].values():
            add(v)
    return out


def outputs(recipe: dict) -> list[str]:
    out: list[str] = []

    def add(r):
        if isinstance(r, str):
            out.append(r)
        elif isinstance(r, dict):
            name = r.get("id") or r.get("item")
            if isinstance(r.get("fluid"), str):
                out.append("fluid:" + r["fluid"])
            elif isinstance(name, str):
                out.append(name)
            else:                                        # {item: {id}}, {stack: {...}}, {drops: [...]}
                for k in ("item", "stack", "drops", "result"):
                    if isinstance(r.get(k), (dict, list, str)):
                        add(r[k])
        elif isinstance(r, list):
            for x in r:
                add(x)
    for k in OUTPUT_KEYS + _FLUID_OUTPUT_KEYS:
        if k in recipe:
            add(recipe[k])
    return out


def conditions_ok(recipe: dict, item_tags: dict, mods: set) -> bool:
    """Evaluate a recipe's ``neoforge:conditions`` / ``forge:conditions`` well enough to drop recipes that cannot load:
    a mod that is not installed, an empty tag, not/and/or of those. Anything unknown counts as met."""
    def ok(c) -> bool:
        if not isinstance(c, dict):
            return True
        t = str(c.get("type", "")).split(":")[-1]
        if t == "mod_loaded":
            return c.get("modid") in mods
        if t == "tag_empty":
            return not item_tags.get(str(c.get("tag", "")).lstrip("#"))
        if t == "not":
            return not ok(c.get("value"))
        if t == "and":
            return all(ok(x) for x in c.get("values", []))
        if t == "or":
            return any(ok(x) for x in c.get("values", []))
        if t == "false":
            return False
        return True
    for key in ("neoforge:conditions", "forge:conditions", "fabric:load_conditions"):
        if not all(ok(c) for c in recipe.get(key, []) or []):
            return False
    return True


def compute_depths(recipes: Iterable[dict], item_tags: dict, raw: set, max_rounds: int = 60, mods: set | None = None, stations=None) -> dict[str, int]:
    """{item id: depth} for every item that can be reached from ``raw``; raw items are depth 0.
    ``stations``: a layering.stations.StationMap; a recipe also needs its machine, so it is no shallower than it.
    ``mods``: installed mod ids, to drop recipes that need a mod that is not there (None: do not check)."""
    depth = {i: 0 for i in raw}
    pending = []                            # (outputs, slots) for recipes not yet usable
    for r in recipes:
        if not conditions_ok(r, item_tags, mods if mods is not None else {c.get("modid") for k in ("neoforge:conditions", "forge:conditions") for c in r.get(k, []) or [] if isinstance(c, dict)}):
            continue
        outs = outputs(r)
        slots = ingredient_slots(r, item_tags)
        if stations is not None and r.get("type"):
            slots = slots + [x for x in stations.slots(r["type"])]
        if outs and slots:
            pending.append((outs, slots))
    for rnd in range(1, max_rounds + 1):
        found: dict[str, int] = {}
        still = []
        for outs, slots in pending:
            if all(any(a in depth for a in alts) for alts in slots):
                for o in outs:
                    if o not in depth:
                        found[o] = rnd
            else:
                still.append((outs, slots))
        if not found:
            break
        depth.update(found)
        pending = [(o, s) for o, s in still if any(x not in depth for x in o)]
    return depth


def recipe_index(recipes: Iterable[dict], item_tags: dict, mods: set | None = None) -> dict[str, list[dict]]:
    """{output id: the recipes that can load and make it}, for blocker()."""
    by_out: dict[str, list[dict]] = {}
    for r in recipes:
        if conditions_ok(r, item_tags, mods if mods is not None else {c.get("modid") for k in ("neoforge:conditions", "forge:conditions") for c in r.get(k, []) or [] if isinstance(c, dict)}):
            for o in outputs(r):
                by_out.setdefault(o, []).append(r)
    return by_out


def blocker(item: str, by_out: dict[str, list[dict]], item_tags: dict, depth: dict, stations=None, hops: int = 8) -> list[str]:
    """Why ``item`` has no depth: follows the closest recipe to the first thing that cannot be obtained.
    Returns a chain of ids; a last entry of "" means a thing on the chain has no recipe at all."""
    chain, seen = [item], {item}
    cur = item
    for _ in range(hops):
        best = None
        for r in by_out.get(cur, []):
            slots = ingredient_slots(r, item_tags) + (stations.slots(r["type"]) if stations is not None and r.get("type") else [])
            miss = [s for s in slots if not any(a in depth for a in s)]
            if best is None or len(miss) < len(best):
                best = miss
        if best is None:
            return chain + [""]
        nxt = next((s[0] for s in best if s and s[0] not in seen), None)
        if nxt is None:
            return chain
        chain.append(nxt); seen.add(nxt); cur = nxt
    return chain
