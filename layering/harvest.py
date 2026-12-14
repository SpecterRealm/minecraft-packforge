"""Harvesting needs a tool: a block that only drops with the right tool is not free just because it is in the world.

Stone drops cobblestone only to a pickaxe, so cobblestone needs a pickaxe first, and the first pickaxe has to be one
that needs no cobblestone (wood). Raw items whose every natural source is such a block get a "harvest" recipe whose
one ingredient is any tool that can break it; depth then works it out, loops included."""
from __future__ import annotations

import re

TOOL_TAGS = {"pickaxe": "minecraft:pickaxes", "axe": "minecraft:axes", "shovel": "minecraft:shovels", "hoe": "minecraft:hoes"}
TIERS = ("wooden", "stone", "iron", "diamond", "netherite")
NEEDS = {"minecraft:needs_stone_tool": 1, "minecraft:needs_iron_tool": 2, "minecraft:needs_diamond_tool": 3,
         "c:needs_netherite_tool": 4, "neoforge:needs_netherite_tool": 4}
_INCORRECT = re.compile(r"incorrect_for_(\w+?)_tool")
TYPE = "packforge:harvest"


def tool_level(tool_text: str) -> int | None:
    """Tier index from a tool component's text (the 'incorrect_for_<tier>_tool' rule)."""
    m = _INCORRECT.search(tool_text or "")
    if not m:
        return None
    name = {"wood": "wooden", "gold": "wooden", "golden": "wooden"}.get(m.group(1), m.group(1))
    return TIERS.index(name) if name in TIERS else None


def block_need(block: str, requires_tool: dict, block_tags: dict) -> tuple[set, int] | None:
    """(tool kinds, tier) a block needs to drop anything, or None when a hand will do."""
    if not requires_tool.get(block):
        return None
    kinds = {k for k in TOOL_TAGS if block in block_tags.get(f"minecraft:mineable/{k}", ())}
    if not kinds:
        return None                       # needs some tool we cannot name (shears, a mod's own): do not gate it
    tier = max((t for tag, t in NEEDS.items() if block in block_tags.get(tag, ())), default=0)
    return kinds, tier


def tools_for(item_tags: dict, levels: dict) -> dict[str, list[tuple[str, int]]]:
    """{tool kind: [(item, tier)]}; items with an unknown tier are left out."""
    out: dict[str, list] = {}
    for kind, tag in TOOL_TAGS.items():
        out[kind] = [(i, levels[i]) for i in item_tags.get(tag, []) if levels.get(i) is not None]
    return out


def recipes(raw: set, blocks: set, requires_tool: dict, block_tags: dict, loot_index: dict, tools: dict) -> tuple[list[dict], set]:
    """Harvest recipes for raw items that only come from tool-gated blocks, and the set of those items.

    ``loot_index``: {item: [{kind, source, note}]} from loot.index. An item counts as gated only when every block it
    comes from (itself, or a raw block whose loot drops it) needs a tool, and no mob, fishing or other natural source gives it."""
    out, gated = [], set()
    for item in sorted(raw):
        entries = [e for e in loot_index.get(item, []) if e.get("note") != "silk touch"]
        if any(e.get("kind") in ("entity", "fishing", "gift", "archaeology") for e in entries):
            continue
        # only blocks the player can find in the world count (themselves raw); a mod block that drops it (say a block
        # only seen with a special sight) is not a way round the tool
        sources = {e["source"] for e in entries if e.get("kind") == "block" and e["source"] in raw}
        if item in blocks:
            sources.add(item)
        if not sources:
            continue
        needs = [block_need(b, requires_tool, block_tags) for b in sources]
        if any(n is None for n in needs):
            continue
        tier = min(t for _, t in needs)
        kinds = set().union(*(k for k, t in needs if t == tier))
        alts = sorted({i for k in kinds for i, lv in tools.get(k, []) if lv >= tier})
        if not alts:
            continue
        out.append({"type": TYPE, "ingredients": [[{"item": i} for i in alts]], "result": {"id": item}})
        gated.add(item)
    return out, gated
