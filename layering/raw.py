"""Raw materials: what a player can get from the overworld as it is, by hand or with simple tools.

Depth 0 of the board's "layer" measure is exactly this set, so everything else is something the player has to make:
a recipe, a sieve, a machine. A pack describes its own world in ``workspace/<pack>/layers.json``; anything missing
takes the defaults here (vanilla overworld natural resources, no ores).

What does not count as raw, on purpose:
- chest, archaeology and fishing loot (luck, not a source you can plan on);
- every block's own drop (the old board treated each placed block as free, so a machine started at depth 0);
- ores, unless the pack says ``ores_generate`` (many packs turn overworld ores off and replace them with processing);
- modded natural content, unless the pack lists it (``raw_items`` / ``raw_tags`` with ``namespaces``).
"""
from __future__ import annotations

import fnmatch
import json
from pathlib import Path

DEFAULTS = {
    "ores_generate": False,
    # A raw block that only drops to the right tool (stone, ores) needs that tool first (layering/harvest.py).
    "harvest_needs_tools": True,
    # Item tags whose members (in `namespaces`) are natural: trees, sand, stone, flowers.
    "raw_tags": ["minecraft:logs", "minecraft:leaves", "minecraft:saplings", "minecraft:flowers", "minecraft:sand",
                 "c:cobblestones", "c:stones", "c:gravels", "c:sands"],
    "namespaces": ["minecraft"],
    # Individual items, with the full id (a * glob is allowed).
    "raw_items": [
        "minecraft:dirt", "minecraft:grass_block", "minecraft:coarse_dirt", "minecraft:podzol", "minecraft:mycelium",
        "minecraft:clay", "minecraft:clay_ball", "minecraft:gravel", "minecraft:flint", "minecraft:sand",
        "minecraft:red_sand", "minecraft:sandstone", "minecraft:red_sandstone", "minecraft:stone", "minecraft:cobblestone",
        "minecraft:andesite", "minecraft:granite", "minecraft:diorite", "minecraft:deepslate", "minecraft:tuff",
        "minecraft:snow_block", "minecraft:snowball", "minecraft:ice", "minecraft:cactus", "minecraft:sugar_cane",
        "minecraft:vine", "minecraft:pumpkin", "minecraft:melon", "minecraft:bamboo", "minecraft:kelp", "minecraft:seagrass",
        "minecraft:wheat_seeds", "minecraft:wheat", "minecraft:carrot", "minecraft:potato", "minecraft:beetroot",
        "minecraft:beetroot_seeds", "minecraft:melon_seeds", "minecraft:pumpkin_seeds", "minecraft:apple", "minecraft:cocoa_beans", "minecraft:short_grass", "minecraft:fern", "minecraft:dead_bush", "minecraft:lily_pad",
        "minecraft:moss_block", "minecraft:sweet_berries", "minecraft:brown_mushroom", "minecraft:red_mushroom",
    ],
    # Common overworld mobs a player meets early; their drops count as raw.
    "raw_entities": ["minecraft:zombie", "minecraft:skeleton", "minecraft:spider", "minecraft:creeper", "minecraft:cow",
                     "minecraft:pig", "minecraft:chicken", "minecraft:sheep"],
    # Fluids a player finds as they are (written "fluid:<id>")
    "raw_fluids": ["minecraft:water", "minecraft:lava"],
    # Never raw, whatever the rules above say.
    "exclude_items": [],
}


def load_config(path: Path | None) -> dict:
    """The defaults, with the pack's layers.json on top: lists add to the defaults, ``ores_generate`` replaces."""
    cfg = {k: (list(v) if isinstance(v, list) else v) for k, v in DEFAULTS.items()}
    if path is not None:
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        for k, v in data.items():
            if k in cfg and type(v) is type(cfg[k]):
                cfg[k] = cfg[k] + [x for x in v if x not in cfg[k]] if isinstance(v, list) else v   # lists add to the defaults
    return cfg


RARE = 0.2     # a drop with a chance below this is not something the player can plan on


def _chance(conds) -> float:
    """The lowest drop chance among a loot pool's or entry's conditions (1.0 when it has none)."""
    low = 1.0
    for c in conds or []:
        if not isinstance(c, dict):
            continue
        for k in ("chance", "unenchanted_chance"):
            if isinstance(c.get(k), (int, float)):
                low = min(low, float(c[k]))
        if isinstance(c.get("chances"), list) and c["chances"] and isinstance(c["chances"][0], (int, float)):
            low = min(low, float(c["chances"][0]))
    return low


def _loot_items(table: dict) -> list[str]:
    """Items a loot table drops often enough to count (not the 2.5% iron ingot a zombie sometimes carries)."""
    out: list[str] = []

    def walk(entries, chance):
        for e in entries or []:
            c = min(chance, _chance(e.get("conditions")))
            if c < RARE:
                continue
            if e.get("type") in ("minecraft:item", "item") and e.get("name"):
                out.append(e["name"])
            walk(e.get("children"), c)
    for pool in table.get("pools", []):
        walk(pool.get("entries"), _chance(pool.get("conditions")))
    return out


def _loot_key(item_or_entity: str, kind: str) -> str:
    ns, _, name = item_or_entity.partition(":")
    return f"{ns}:{kind}/{name}"


def raw_items(items: set, item_tags: dict, sources: dict, cfg: dict) -> set:
    """The depth-0 items of a pack: every id in ``items`` that is natural under ``cfg``."""
    ns = tuple(n + ":" for n in cfg["namespaces"])
    raw: set[str] = set()
    for tag in cfg["raw_tags"]:
        raw.update(i for i in item_tags.get(tag, []) if i.startswith(ns))
    known = sorted(items)
    for spec in cfg["raw_items"]:                    # an id, or a glob such as "ars_nouveau:sourcestone*"
        raw.update(fnmatch.filter(known, spec) if "*" in spec else [spec])
    ores: set[str] = set()
    if cfg["ores_generate"]:
        ores = {i for i in item_tags.get("c:ores", []) if i.startswith(ns)}
        raw.update(ores)
    # What natural blocks and common mobs drop (gravel gives flint, leaves give sticks, zombies give rotten flesh)
    blocks, entities = sources.get("block", {}), sources.get("entity", {})
    for item in list(raw):
        table = blocks.get(_loot_key(item, "blocks"))
        if table:
            raw.update(_loot_items(table))
    for ent in cfg["raw_entities"]:
        table = entities.get(_loot_key(ent, "entities"))
        if table:
            raw.update(_loot_items(table))
    raw -= set(cfg["exclude_items"])
    return {i for i in raw if i in items} | {"fluid:" + f for f in cfg["raw_fluids"]}
