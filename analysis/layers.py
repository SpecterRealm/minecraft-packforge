"""Capability layers: every item placed in the first layer a player can reach it, starting from what they collect by hand.

Layer 0 is the drops of world blocks that need no tool. Layer N+1 is every item newly craftable or mineable with the
items and capabilities held after layer N. A capability is a station (a block a recipe type needs, mapped by hand in
stations.json) or a tool level (wood to netherite, read from block tags). Optional cuts in the pack's milestones file
group layers into tiers.
"""
from __future__ import annotations

import fnmatch
import json
import re
from pathlib import Path
from typing import Any

try:  # package import (python -m tools.cp_analysis) or flat import (tests)
    from .graph import SnapshotGraph, _loot_items_from_table, _result_id
    from .tiers import ingredient_slots
except ImportError:  # pragma: no cover
    from graph import SnapshotGraph, _loot_items_from_table, _result_id  # type: ignore[no-redef]
    from tiers import ingredient_slots  # type: ignore[no-redef]

STATIONS_PATH = Path(__file__).resolve().parent / "stations.json"
TOOL_LEVELS = ("wood", "stone", "iron", "diamond", "netherite")
HAND = -1
_LEVEL_WORDS = {"wood": 0, "wooden": 0, "gold": 0, "golden": 0, "stone": 1, "iron": 2, "diamond": 3, "netherite": 4}
_NEEDS = re.compile(r"(?:^|/|:)needs_([a-z]+)_tool$")
_INCORRECT = re.compile(r"(?:^|/|:)incorrect_for_([a-z]+)_tool$")
PICKAXE_TAG = "minecraft:mineable/pickaxe"
CRAFTING_TYPES = ("minecraft:crafting_shaped", "minecraft:crafting_shapeless")
GAPS = [
    "a block counts as found in the world when it has a loot table and either no recipe makes it, or it is listed in stations.json world_block_ids or is in a world_block_tags tag; worldgen is not captured",
    "loot table conditions (silk touch, fortune, chance) are ignored: every listed drop counts",
    "pickaxe-mineable blocks need at least a wooden pickaxe; axe, shovel and hoe blocks drop by hand",
    "mob drops, dimension access, fluids and machine power are not capabilities yet",
]


def normalize_type(recipe_type: Any) -> str:
    t = str(recipe_type or "")
    return t if ":" in t else f"minecraft:{t}"


def fits_2x2(recipe: dict[str, Any]) -> bool:
    pattern = recipe.get("pattern")
    if isinstance(pattern, list):
        return len(pattern) <= 2 and all(len(row) <= 2 for row in pattern)
    ingredients = recipe.get("ingredients")
    return isinstance(ingredients, list) and len(ingredients) <= 4


class Stations:
    def __init__(self, data: dict[str, Any]) -> None:
        self.recipe_types: dict[str, list[Any]] = data.get("recipe_types", {})
        self.tool_levels: dict[str, list[Any]] = data.get("tool_levels", {})
        self.world_block_tags: list[str] = data.get("world_block_tags", [])
        self.world_block_ids: list[str] = data.get("world_block_ids", [])
        for key, ids in (("world_block_tags", self.world_block_tags), ("world_block_ids", self.world_block_ids)):
            if not isinstance(ids, list) or not all(isinstance(t, str) for t in ids):
                raise ValueError(f"stations: {key} must be a list of strings")
        for level in self.tool_levels:
            if level not in TOOL_LEVELS:
                raise ValueError(f"stations: tool level '{level}' is not one of {', '.join(TOOL_LEVELS)}")
        for where, table in (("recipe_types", self.recipe_types), ("tool_levels", self.tool_levels)):
            for key, alts in table.items():
                if not isinstance(alts, list):
                    raise ValueError(f"stations: {where}.{key} must be a list of alternatives")

    @classmethod
    def load(cls, path: str | Path | None = None) -> "Stations":
        with open(path or STATIONS_PATH, encoding="utf-8") as f:
            return cls(json.load(f))


def _alt_name(alt: Any) -> str:
    return " + ".join(alt) if isinstance(alt, list) else str(alt)


class _Resolver:
    def __init__(self, g: SnapshotGraph, known: set[str]) -> None:
        self._g = g
        self._known = sorted(known)
        self._cache: dict[str, frozenset[str]] = {}

    def members(self, spec: str) -> frozenset[str]:
        if spec not in self._cache:
            if spec.startswith("#"):
                found = self._g.tag_members(spec[1:])
            elif "*" in spec:
                found = set(fnmatch.filter(self._known, spec))
            else:
                found = {spec}
            self._cache[spec] = frozenset(found)
        return self._cache[spec]

    def requirement(self, alts: list[Any]) -> list[tuple[str, list[frozenset[str]]]]:
        return [(_alt_name(a), [self.members(s) for s in (a if isinstance(a, list) else [a])]) for a in alts]


def _first_layer(members: frozenset[str], layer_of: dict[str, int]) -> tuple[int, str] | None:
    best = None
    for m in members:
        n = layer_of.get(m)
        if n is not None and (best is None or (n, m) < best):
            best = (n, m)
    return best


def _requirement_layer(req: list[tuple[str, list[frozenset[str]]]], layer_of: dict[str, int]) -> tuple[int, str, list[str]] | None:
    best = None
    for name, parts in req:
        got = [_first_layer(p, layer_of) for p in parts]
        if any(x is None for x in got):
            continue
        cand = (max(x[0] for x in got), name, [x[1] for x in got])  # type: ignore[index]
        if best is None or cand[0] < best[0]:
            best = cand
    return best


def block_levels(block_tags: dict[str, list[str]]) -> dict[str, int]:
    need: dict[str, int] = {b: 0 for b in block_tags.get(PICKAXE_TAG, [])}
    for tag, members in block_tags.items():
        level = None
        m = _NEEDS.search(tag)
        if m and m.group(1) in _LEVEL_WORDS:
            level = _LEVEL_WORDS[m.group(1)]
        m = _INCORRECT.search(tag)
        if m and m.group(1) in _LEVEL_WORDS:
            level = _LEVEL_WORDS[m.group(1)] + 1
        if level is None:
            continue
        for b in members:
            if not b.startswith("#"):
                need[b] = max(need.get(b, HAND), level)
    return need


def world_blocks(g: SnapshotGraph, natural_tags: list[str], natural_ids: list[str]) -> dict[str, list[str]]:
    made = g.recipe_outputs
    natural = set(natural_ids) | {b for t in natural_tags for b in g.block_tags.get(t, [])}
    out: dict[str, list[str]] = {}
    for table_id, table in g.sources.get("block", {}).items():
        ns, _, path = table_id.partition(":")
        if not path.startswith("blocks/"):
            continue
        block = f"{ns}:{path[len('blocks/'):]}"
        drops = sorted({d for d in _loot_items_from_table(table) if d != "minecraft:air"})
        if block in made and block not in natural:
            continue
        if drops:
            out[block] = drops
    return out


def load_cuts(path: str | Path) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    cuts = data.get("cuts", [])
    tier_ids = {t.get("id") for t in data.get("tiers", [])}
    seen: set[int] = set()
    for c in cuts:
        if not isinstance(c, dict) or not isinstance(c.get("tier"), str) or not isinstance(c.get("layer"), int) or c["layer"] < 0:
            raise ValueError(f"cuts: each cut is {{\"tier\": <tier id>, \"layer\": <layer, 0 or more>}}: {c!r}")
        if tier_ids and c["tier"] not in tier_ids:
            raise ValueError(f"cuts: tier '{c['tier']}' is not a tier id in {path}")
        if c["layer"] in seen:
            raise ValueError(f"cuts: two cuts start at layer {c['layer']}")
        seen.add(c["layer"])
    return sorted(cuts, key=lambda c: c["layer"])


def tier_of(layer: int, cuts: list[dict[str, Any]]) -> str | None:
    tier = None
    for c in cuts:
        if c["layer"] <= layer:
            tier = c["tier"]
    return tier


def compute_layers(g: SnapshotGraph, stations: Stations, cuts: list[dict[str, Any]] | None = None, sample: int = 8) -> dict[str, Any]:
    cuts = cuts or []
    known = set(g.items) | g.recipe_outputs | g.loot_drops
    res = _Resolver(g, known)
    type_req = {t: res.requirement(alts) for t, alts in stations.recipe_types.items()}
    tool_req = {lvl: res.requirement(alts) for lvl, alts in stations.tool_levels.items()}

    unmapped: dict[str, int] = {}
    unreadable: dict[str, int] = {}
    recipes: list[tuple[str, str, str, list[list[str]], str | None]] = []
    for rid, r in g.recipes.items():
        out = _result_id(r)
        if not out:
            continue
        rtype = normalize_type(r.get("type"))
        if rtype in CRAFTING_TYPES and fits_2x2(r):
            station_type = None
        elif rtype in type_req:
            station_type = rtype if type_req[rtype] else None
        else:
            unmapped[rtype] = unmapped.get(rtype, 0) + 1
            continue
        slots = ingredient_slots(r)
        if not slots:
            unreadable[rtype] = unreadable.get(rtype, 0) + 1
            continue
        recipes.append((rid, rtype, out, slots, station_type))

    levels = block_levels(g.block_tags)
    blocks = world_blocks(g, stations.world_block_tags, stations.world_block_ids)

    layer_of: dict[str, int] = {}
    why: dict[str, dict[str, Any]] = {}
    for block, drops in sorted(blocks.items()):
        if levels.get(block, HAND) == HAND:
            for d in drops:
                if d not in layer_of:
                    layer_of[d] = 0
                    why[d] = {"via": "block", "block": block, "tool": None}

    n = 0
    while True:
        held = HAND
        held_by: dict[int, tuple[int, str, list[str]]] = {}
        for lvl, req in tool_req.items():
            got = _requirement_layer(req, layer_of)
            if got is not None:
                held_by[_LEVEL_WORDS[lvl]] = got
                held = max(held, _LEVEL_WORDS[lvl])
        new: dict[str, dict[str, Any]] = {}
        for block, drops in sorted(blocks.items()):
            need = levels.get(block, HAND)
            if need == HAND or need > held:
                continue
            via = min((held_by[k] for k in held_by if k >= need), key=lambda x: x[0])
            for d in drops:
                if d not in layer_of and d not in new:
                    new[d] = {"via": "block", "block": block, "tool": TOOL_LEVELS[need], "tool_item": via[2][0], "tool_layer": via[0]}
        tag_best: dict[str, tuple[int, str] | None] = {}
        station_best: dict[str, tuple[int, str, list[str]] | None] = {}
        for rid, rtype, out, slots, station_type in recipes:
            if out in layer_of or out in new:
                continue
            station = None
            if station_type is not None:
                if station_type not in station_best:
                    station_best[station_type] = _requirement_layer(type_req[station_type], layer_of)
                station = station_best[station_type]
                if station is None:
                    continue
            inputs = []
            for slot in slots:
                best = None
                for alt in slot:
                    if alt.startswith("#"):
                        if alt not in tag_best:
                            tag_best[alt] = _first_layer(res.members(alt), layer_of)
                        cand = tag_best[alt]
                    else:
                        cand = (layer_of[alt], alt) if alt in layer_of else None
                    if cand is not None and (best is None or cand < best):
                        best = cand
                if best is None:
                    break
                inputs.append({"item": best[1], "layer": best[0]})
            else:
                entry: dict[str, Any] = {"via": "recipe", "recipe": rid, "type": rtype, "inputs": inputs, "station": None}
                if station is not None:
                    entry.update(station=station[1], station_item=" + ".join(station[2]), station_layer=station[0])
                new[out] = entry
        if not new:
            break
        n += 1
        for item, entry in new.items():
            layer_of[item] = n
            why[item] = entry

    return _report(g, layer_of, why, type_req, tool_req, unmapped, unreadable, cuts, sample)


def _report(g, layer_of, why, type_req, tool_req, unmapped, unreadable, cuts, sample) -> dict[str, Any]:
    deepest = max(layer_of.values(), default=-1)
    gained: dict[int, list[dict[str, Any]]] = {}
    stations: dict[tuple[int, str, str], list[str]] = {}
    for rtype, req in type_req.items():
        got = _requirement_layer(req, layer_of)
        if got is not None:
            stations.setdefault((got[0], got[1], " + ".join(got[2])), []).append(rtype)
    for (n, name, item), types in sorted(stations.items()):
        gained.setdefault(n, []).append({"kind": "station", "station": name, "item": item, "opens": sorted(types)})
    level_layer: dict[int, tuple[int, str]] = {}
    for lvl, req in tool_req.items():
        got = _requirement_layer(req, layer_of)
        if got is not None:
            level_layer[_LEVEL_WORDS[lvl]] = (got[0], got[2][0])
    for k, lvl in enumerate(TOOL_LEVELS):
        higher = [level_layer[j] for j in level_layer if j >= k]
        if higher:
            n, item = min(higher)
            gained.setdefault(n, []).append({"kind": "tool", "level": lvl, "item": item})

    by_layer: dict[int, list[str]] = {}
    for item, n in layer_of.items():
        by_layer.setdefault(n, []).append(item)
    layers = []
    for n in range(deepest + 1):
        items = sorted(by_layer.get(n, []))
        layers.append({"layer": n, "tier": tier_of(n, cuts), "count": len(items), "sample": items[:sample], "capabilities": gained.get(n, [])})
    return {
        "pack": g.meta.get("pack"),
        "cuts": cuts,
        "layers": layers,
        "items": {i: {"layer": n, "tier": tier_of(n, cuts)} for i, n in sorted(layer_of.items())},
        "why": why,
        "unreachable": sorted(set(g.items) - set(layer_of)),
        "unmapped_types": dict(sorted(unmapped.items(), key=lambda kv: (-kv[1], kv[0]))),
        "unreadable_recipes": dict(sorted(unreadable.items(), key=lambda kv: (-kv[1], kv[0]))),
        "gaps": GAPS,
    }


def explain(rep: dict[str, Any], item: str) -> dict[str, Any] | None:
    if item not in rep["items"]:
        return None
    return {"item": item, **rep["items"][item], **rep["why"][item]}
