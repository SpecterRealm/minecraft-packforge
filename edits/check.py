"""Sense checks for a recipe the builder is about to save: loops nobody can start, and inputs nothing gives.

    check(recipe, recipe_id, pack) -> [{"level": "block" | "loop" | "warn", "code", "text", "items"}]

"block": a loop with no other way in, so nobody could ever make the first one; the builder will not save it.
"loop": the recipe takes its own result, but the first one comes from elsewhere (repair, recolour, reset, upgrade, or an
easier second recipe): the author confirms it. "warn": an input nothing in the pack gives. The search reuses the pack's indexes (recipes by result, item depth from the layer pass,
tag members) and stops after a few steps, so it answers in well under a second on a large pack.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from layering.depth import ingredient_slots

DEPTH = 4             # recipe steps followed below an input before assuming it can be made some other way
BUDGET = 20000        # items examined per check, so a huge tag web cannot stall the request


@dataclass
class Pack:
    """The parts of a loaded pack the checks read."""
    recipes: dict[str, dict]
    recipes_by_result: dict[str, list[str]]
    item_to_layer: dict[str, int]
    tag_to_items: dict[str, list[str]]
    given: set[str] = field(default_factory=set)    # raw materials and hand-set sources: had without any recipe
    name_of: Callable[[str], str] = lambda i: i


def _alt(x) -> tuple[str, str] | None:
    """One ingredient alternative as ("item" | "tag", id)."""
    if isinstance(x, str):
        return ("tag", x[1:]) if x.startswith("#") else ("item", x)
    if isinstance(x, dict):
        if isinstance(x.get("item"), str):
            return ("item", x["item"])
        if isinstance(x.get("tag"), str):
            return ("tag", x["tag"].lstrip("#"))
    return None


def input_slots(recipe: dict) -> list[list[tuple[str, str]]]:
    """The builder's recipe types: each input slot as its alternatives (a list ingredient means any one of them)."""
    raw = []
    if isinstance(recipe.get("key"), dict):
        raw += list(recipe["key"].values())
    if isinstance(recipe.get("ingredients"), list):
        raw += recipe["ingredients"]
    for k in ("ingredient", "mesh"):
        if k in recipe:
            raw.append(recipe[k])
    out = []
    for slot in raw:
        alts = [a for a in (_alt(x) for x in (slot if isinstance(slot, list) else [slot])) if a]
        if alts and alts not in out:
            out.append(alts)
    return out


def _a(noun: str) -> str:
    return ("an " if noun[:1].lower() in "aeiou" else "a ") + noun


def _result(recipe: dict) -> str | None:
    r = recipe.get("result")
    if isinstance(r, str):
        return r
    return (r.get("id") or r.get("item")) if isinstance(r, dict) else None


class _Search:
    """Can an item be had without first holding `target`? Follows the pack's recipes a few steps down."""

    def __init__(self, pack: Pack, target: str, recipe_id: str | None):
        self.p, self.target, self.rid = pack, target, recipe_id
        self.target_layer = pack.item_to_layer.get(target)
        old = pack.recipes.get(recipe_id) if recipe_id else None
        self.old_result = _result(old) if isinstance(old, dict) else None
        self.memo: dict[str, bool] = {}
        self.why: dict[str, str] = {}        # item -> the item that blocks its first recipe, for the chain in the text
        self.open: set[str] = set()
        self.left = BUDGET

    def makers(self, item: str) -> list[str]:
        return [r for r in self.p.recipes_by_result.get(item, []) if r != self.rid and r in self.p.recipes]

    def free(self, item: str, depth: int = DEPTH) -> bool:
        """True unless every way to make `item` (within `depth` steps) needs `target` first."""
        if item == self.target:
            return False
        if item in self.memo:
            return self.memo[item]
        if item.startswith("fluid:") or item in self.p.given or depth <= 0 or self.left <= 0:
            return True
        layer = self.p.item_to_layer.get(item)
        if layer is not None and item != self.old_result and (self.target_layer is None or layer <= self.target_layer):
            # Depth is the shortest way in, built only from shallower items, so it never passes through the target
            # when the target is as deep or unreachable.
            return True
        makers = self.makers(item)
        if not makers:
            return True        # had some way the recipes do not show (loot, a runtime recipe), or not at all: not a loop
        if item in self.open:
            return False
        self.left -= 1
        self.open.add(item)
        cyclic = False
        ok = False
        for rid in makers:
            blocked = None
            for slot in ingredient_slots(self.p.recipes[rid], self.p.tag_to_items):
                if slot and not any(self.free(i, depth - 1) for i in slot):
                    blocked = next((i for i in slot if i == self.target), slot[0])
                    cyclic |= any(i in self.open for i in slot)
                    break
            if blocked is None:
                ok = True
                break
            self.why.setdefault(item, blocked)
        self.open.discard(item)
        if ok or not cyclic:
            self.memo[item] = ok
        return ok

    def other_way(self) -> str | None:
        """How the target can be had without this recipe: "given" (raw, set by hand, or dropped), the id of another
        recipe that makes it from things that do not loop, or None when this recipe would be the only way."""
        if self.target in self.p.given:
            return "given"
        for rid in self.makers(self.target):
            if all(not slot or any(i != self.target and self.free(i) for i in slot)
                   for slot in ingredient_slots(self.p.recipes[rid], self.p.tag_to_items)):
                return rid
        return None

    def chain(self, item: str) -> list[str]:
        out, seen = [item], {item}
        while out[-1] != self.target and out[-1] in self.why and self.why[out[-1]] not in seen:
            out.append(self.why[out[-1]])
            seen.add(out[-1])
        return out


def check(recipe: dict, recipe_id: str | None, pack: Pack) -> list[dict]:
    target = _result(recipe)
    if not target:
        return []
    name = pack.name_of
    slots = input_slots(recipe)
    problems: list[dict] = []
    flagged: set[str] = set()

    def members(kind: str, ident: str) -> list[str]:
        return [ident] if kind == "item" else list(pack.tag_to_items.get(ident, []))

    search = _Search(pack, target, recipe_id)
    other_way = search.other_way()    # if so, a loop back to the result is harmless (a block <-> ingot pair)

    # 1. The result is one of its own inputs. Fine when the first one comes from somewhere else (a recolor, a reset,
    #    an upgrade, or an easier recipe added once the hard one is built); a hard stop when this is the only way.
    looped = []
    for slot in slots:
        if all(target in members(*a) for a in slot):
            looped.append(slot)
            tags = [a[1] for a in slot if a[0] == "tag"]
            via = f" (through the tag #{tags[0]}, which includes it)" if tags and len(tags) == len(slot) else ""
            if not any(p["code"] == "needs_itself" for p in problems):
                first = (None if other_way is None else "the game gives it (raw, found or dropped)" if other_way == "given"
                         else f"the recipe {other_way} makes it without one")
                problems.append({"level": "block" if first is None else "loop", "code": "needs_itself",
                                 "items": [target] + [f"#{t}" for t in tags] + ([other_way] if first and other_way != "given" else []),
                                 "text": (f"{name(target)} needs {_a(name(target))}{via} to make, and nothing else makes or gives it: "
                                          "nobody can make the first one." if first is None else
                                          f"{name(target)} needs {_a(name(target))}{via} to make. That works only because {first}: "
                                          "save it if this is meant as a second way (a recolor, reset or upgrade).")})
            flagged.add(target)

    # 2. An input whose only recipes need this recipe's result, a few steps down (only reported with no other way in).
    for slot in slots:
        if slot in looped or other_way:
            continue
        alts = [i for a in slot for i in members(*a)]
        if not alts or any(search.free(i) for i in alts):
            continue
        item = next((i for i in alts if search.why.get(i)), alts[0])
        chain = search.chain(item)
        if chain[-1] != search.target:
            chain.append(search.target)
        n = [name(i) for i in chain]
        tail = n[1] if len(n) == 2 else " → ".join(n[1:])
        text = (f"{name(target)} needs {n[0]}, and the only ways to make {n[0]} need {tail}"
                if len(n) == 2 else f"{name(target)} needs {n[0]}, and the only ways to make {n[0]} go through {tail}")
        problems.append({"level": "block", "code": "loop_through", "items": chain,
                         "text": text + ": nobody can make the first one."})
        flagged.update(alts)

    # 3. Inputs nothing in the pack makes or gives.
    def obtainable(i: str) -> bool:
        if i in pack.given or i.startswith("fluid:"):
            return True
        if i not in pack.item_to_layer:
            return False
        if search.old_result == i:     # the edited recipe's old version must not count as a way to get its input
            return bool(search.makers(i))
        return True

    for slot in slots:
        alts = [(a, members(*a)) for a in slot]
        if any(i in flagged for _, m in alts for i in m) or any(obtainable(i) for _, m in alts for i in m):
            continue
        kind, ident = slot[0]
        if kind == "tag":
            empty = not pack.tag_to_items.get(ident)
            text = (f"The tag #{ident} has no items in this pack, so nothing can fill that slot." if empty else
                    f"Nothing in the pack makes or gives any item in the tag #{ident}.")
            items = [f"#{ident}"]
        else:
            made = search.makers(ident)
            text = (f"{name(ident)} has recipes, but none of them can be reached: their own inputs are never given."
                    if made else f"Nothing in the pack makes or gives {name(ident)}.")
            items = [ident]
        problems.append({"level": "warn", "code": "unobtainable", "items": items, "text": text})
    return problems


def _slot_key(x) -> frozenset | None:
    alts = [a for a in (_alt(y) for y in (x if isinstance(x, list) else [x])) if a]
    return frozenset(alts) or None


def _amount_key(a):
    if isinstance(a, (int, float)):
        return ("constant", float(a))
    if isinstance(a, dict):
        return tuple(sorted((k, a[k].split(":")[-1] if k == "type" else a[k]) for k in a if isinstance(a[k], (int, float, str))))
    return None


def fingerprint(recipe: dict):
    """What a recipe does in game, ignoring its id, group, category and how the JSON spells an ingredient:
    two recipes with the same fingerprint are the same recipe."""
    rtype = str(recipe.get("type", "")).split(":")[-1]
    res = recipe.get("result")
    count = res.get("count", 1) if isinstance(res, dict) else 1
    head = (rtype, _result(recipe), count)
    if rtype == "crafting_shaped":
        key = recipe.get("key") or {}
        rows = [str(r) for r in recipe.get("pattern") or []]
        grid = [[_slot_key(key[c]) if c != " " and c in key else None for c in r] for r in rows]
        while grid and not any(grid[0]):          # the pattern can sit anywhere in the grid: compare it trimmed
            grid.pop(0)
        while grid and not any(grid[-1]):
            grid.pop()
        width = max((len(r) for r in grid), default=0)
        grid = [r + [None] * (width - len(r)) for r in grid]
        cols = [c for c in range(width) if any(r[c] for r in grid)]
        cols = list(range(cols[0], cols[-1] + 1)) if cols else []
        return head + (tuple(tuple(r[c] for c in cols) for r in grid),)
    if rtype == "crafting_shapeless":
        return head + (tuple(sorted((_slot_key(x) for x in recipe.get("ingredients") or []), key=repr)),)
    extra = tuple((k, recipe[k]) for k in ("cookingtime", "experience") if k in recipe)
    return head + (_slot_key(recipe.get("ingredient")), _slot_key(recipe.get("mesh")), _amount_key(recipe.get("result_amount"))) + extra


def same_as(recipe: dict, pack: Pack, recipe_id: str | None = None) -> list[str]:
    """Ids of recipes in the pack that already do exactly this (recipe_id itself is listed when nothing changed)."""
    fp = fingerprint(recipe)
    ids = list(pack.recipes_by_result.get(_result(recipe) or "", []))
    if recipe_id and recipe_id not in ids:
        ids.append(recipe_id)
    return [i for i in ids if i in pack.recipes and fingerprint(pack.recipes[i]) == fp]
