"""Categories for items, and for mods from their items (CurseForge's names where they fit).

Every rule reads pack data only (tags, components, tooltips, machines, world generation), so a mod's categories are
what its items actually are, not what anyone said about it. Each item can be in several categories."""
from __future__ import annotations

import re
from collections import Counter

# CurseForge's mod categories, plus a few the pack needs that CurseForge has no name for (marked *)
TOOLS, FOOD, MAGIC, STORAGE, REDSTONE = "Armor, Tools, Weapons", "Food", "Magic", "Storage", "Redstone"
ENERGY, TRANSPORT, PROCESSING, FARMING = "Technology: Energy", "Technology: Transport", "Technology: Processing", "Technology: Farming"
ORES, MOBS, STRUCTURES, BIOMES, DIMENSIONS = "World Gen: Ores and Resources", "World Gen: Mobs", "World Gen: Structures", "World Gen: Biomes", "World Gen: Dimensions"
DECOR, ADVENTURE, BLOCKGEN = "Decoration", "Adventure and RPG", "Resource generation*"
API, PERFORMANCE, MAPS, QOL, FIXES = "API and Library", "Performance", "Map and Information", "Utility & QoL", "Bug Fixes"
ORDER = [TECH := "Technology", ENERGY, PROCESSING, TRANSPORT, FARMING, MAGIC, TOOLS, STORAGE, BLOCKGEN, ORES, MOBS, STRUCTURES, BIOMES,
         DIMENSIONS, FOOD, DECOR, REDSTONE, ADVENTURE, API, PERFORMANCE, MAPS, QOL, FIXES]
COLORS = {"Technology": "#e0a040", "Magic": "#c58cff", "Armor": "#e06060", "Storage": "#6aa7ff", "Resource": "#4fbf8a", "World": "#4fbf8a",
          "Food": "#f0c060", "Decoration": "#d08fb0", "Redstone": "#e06060", "Adventure": "#e07040"}

_TOOL_TAGS = ("minecraft:pickaxes", "minecraft:axes", "minecraft:shovels", "minecraft:hoes", "minecraft:swords", "c:tools", "c:armors",
              "minecraft:head_armor", "minecraft:chest_armor", "minecraft:leg_armor", "minecraft:foot_armor", "c:tools/bow", "c:tools/shield")
_DECOR_TAGS = ("minecraft:stairs", "minecraft:slabs", "minecraft:walls", "minecraft:fences", "minecraft:fence_gates", "minecraft:doors",
               "minecraft:trapdoors", "minecraft:wool_carpets", "minecraft:banners", "minecraft:candles", "c:glass_panes", "c:glass_blocks")
_FARM_TAGS = ("c:seeds", "c:crops", "minecraft:saplings", "c:fruits", "c:vegetables")
_MAGIC = re.compile(r"(mana|spell|rune|ritual|arcane|altar|wand|staff|essence|soul|spirit|sigil|tome|grimoire|enchanter|alchem|vis_|warp|"
                    r"thaum|occult|chalk|pentacle|focus|sourcestone|source_jar|incense|totem)")
_MAGIC_COMP = re.compile(r"^(ars_nouveau|irons_spellbooks|malum|theurgy|occultism|thaumaturge|botania|appliedbotanicalmachinery):")
_TRANSPORT = re.compile(r"(pipe|cable|conduit|duct|conveyor|_belt|tube|transfer_node|item_router|chute|funnel)")
_STORAGE = re.compile(r"(chest|barrel|drawer|backpack|crate|_storage|storage_|_cell$|tank|shulker)")
_REDSTONE = re.compile(r"(redstone|comparator|repeater|piston|observer|sensor|detector|lever|_gate$|logic|signal|pressure_plate)")
_ENERGY = re.compile(r"(generator|battery|capacitor|energy_cube|dynamo|solar|turbine|reactor|accumulator|induction|power_cell)")
_BLOCKGEN = re.compile(r"(cobble.*gen|block_gen|mechanical_generator$|igneous|rock_crusher|stone_generator)")
UNITS = (("FE", re.compile(r"\b(FE|RF)(/t)?\b")), ("J", re.compile(r"\bJ(/t)?\b|Joules")), ("EU", re.compile(r"\bEU(/t)?\b")),
         ("SU", re.compile(r"Stress (Impact|Capacity)")), ("Mana", re.compile(r"\bMana\b")), ("Source", re.compile(r"\bSource\b")))
_UNIT_COMP = {"mekanism:energy": "J", "modern_industrialization:energy": "EU", "appliedbotanicalmachinery:mana": "Mana"}


def item_categories(i: dict) -> tuple[list[str], list[str]]:
    """(categories, power units) for one item.

    ``i``: {id, tags: set, comps: set of component keys, tool: probe dict or None, food: bool, tips: [lines], machine_types: int
    (recipe types it is the machine for), ore: bool (placed by world generation), spawn_egg: bool, loot_only: bool, blockgen: bool}"""
    iid, name = i["id"], i["id"].partition(":")[2]
    tags, comps = i.get("tags", set()), i.get("comps", set())
    tips = " ".join(t for t in i.get("tips", []) if not t.startswith(("Total Energy Stored", "EMC")))   # fuel and EMC values, not power use
    out: set[str] = set()
    if i.get("tool") or any(t in tags for t in _TOOL_TAGS) or name.endswith(("_sword", "_helmet", "_chestplate", "_leggings", "_boots", "_bow")):
        out.add(TOOLS)
    if i.get("food") or "c:foods" in tags:
        out.add(FOOD)
    if _MAGIC.search(name) or any(_MAGIC_COMP.match(c) for c in comps):
        out.add(MAGIC)
    units = sorted({u for c, u in _UNIT_COMP.items() if c in comps} | {u for u, rx in UNITS if rx.search(tips)})
    if units or _ENERGY.search(name):
        out.add(ENERGY)
    if i.get("machine_types"):
        out.add(PROCESSING)
    if _TRANSPORT.search(name):
        out.add(TRANSPORT)
    if any(t in tags for t in _FARM_TAGS) or re.search(r"(seed|sapling|crop|harvester|planter|watering_can|fertili)", name):
        out.add(FARMING)
    if "minecraft:container" in comps or _STORAGE.search(name) or "c:chests" in tags or "c:barrels" in tags:
        out.add(STORAGE)
    if _REDSTONE.search(name) and "ore" not in name:
        out.add(REDSTONE)
    if i.get("ore") or any(t.startswith(("c:ores", "c:raw_materials")) for t in tags):
        out.add(ORES)
    if i.get("spawn_egg") or "c:spawn_eggs" in tags:
        out.add(MOBS)
    if any(t in tags for t in _DECOR_TAGS) or name.startswith(("polished_", "chiseled_", "cut_")) or iid.startswith("mcw"):
        out.add(DECOR)
    if i.get("blockgen") or _BLOCKGEN.search(name):
        out.add(BLOCKGEN)
    if i.get("loot_only") and not out & {DECOR, ORES, FOOD}:
        out.add(ADVENTURE)
    return [c for c in ORDER if c in out], units


def purpose(i: dict) -> str | None:
    """'multi-purpose' for a machine that runs several recipe types or a tool that does several jobs; 'single-purpose' for one."""
    n = max(i.get("machine_types", 0), len((i.get("jobs") or [])))
    return None if n == 0 else ("multi-purpose" if n > 1 else "single-purpose")


_DESC = ((PERFORMANCE, re.compile(r"(performance|optimi[sz]|fps|lag|memory usage|faster load)", re.I)),
         (MAPS, re.compile(r"(minimap|world ?map|waypoint|tooltip|information|hud|shows? (you|the))", re.I)),
         (FIXES, re.compile(r"\b(fix(es)?|bug)\b", re.I)),
         (QOL, re.compile(r"(inventory|sorting|search|recipe viewer|jei|keybind|config|menu|quality of life|convenien)", re.I)),
         (API, re.compile(r"(library|\blib\b|\bapi\b|framework|dependency|core mod|shared code)", re.I)))


def mod_categories(item_cats: list[list[str]], *, items: int, addons: int = 0, description: str = "", name: str = "",
                   biomes: int = 0, structures: int = 0, entities: int = 0, dimensions: int = 0, addon_of: list[str] | None = None) -> list[dict]:
    """[{name, count, share, source}] strongest first: from its items, its world generation, or (for mods with no items)
    its description. ``addon_of``: content mods it requires, which make it an add-on for them."""
    c = Counter(x for cats in item_cats for x in cats)
    out = [{"name": k, "count": n, "share": round(n / max(items, 1), 3), "source": "items"} for k, n in c.items()]
    for k, n in ((BIOMES, biomes), (STRUCTURES, structures), (MOBS, entities), (DIMENSIONS, dimensions)):
        if n and k not in c:
            out.append({"name": k, "count": n, "share": None, "source": "world"})
    if items == 0 and not out:
        text = f"{name} {description}"
        found = [k for k, rx in _DESC if rx.search(text)]
        if addons and API not in found:
            found.insert(0, API)
        out += [{"name": k, "count": 0, "share": None, "source": "description" if k != API or not addons else "add-ons need it"} for k in found[:2]]
    for m in addon_of or []:
        out.append({"name": f"Add-on: {m}", "count": 0, "share": None, "source": "requires"})
    major = [o for o in out if o["source"] != "items" or o["count"] >= min(3, items)]   # ignore a stray item or two
    filler = {DECOR, ADVENTURE}                                     # many items, little to say about what the mod is for
    return sorted(major, key=lambda o: (o["source"] != "items", o["name"] in filler, -(o["count"] or 0)))


def color(cat: str) -> str:
    return next((v for k, v in COLORS.items() if cat.startswith(k)), "#8a8f98")
