"""What a mod adds (CurseForge's category tree) and how it feels (themes), worked out from its items.

Function: every rule reads pack data (tags, components, tooltips, machines, world generation), so a mod's categories are
what its items actually are. Each category has a written meaning (DEFINITIONS) that says what earns it.
Theme: magic, industrial, sci-fi and so on describe the look, not what it does. Pack data can only hint at it (THEME_HINTS);
the theme you set in the library is the one that counts."""
from __future__ import annotations

import re
from collections import Counter

# CurseForge's mod category tree (Minecraft mods), as on its browse page.
TREE = {
    "Addons": ["Applied Energistics 2", "Blood Magic", "Buildcraft", "CraftTweaker", "Create", "Farmer's Delight", "Forestry",
               "Galacticraft", "Industrial Craft", "Integrated Dynamics", "KubeJS", "Refined Storage", "Skyblock", "Thaumcraft",
               "Thermal Expansion", "Tinker's Construct", "Twilight Forest"],
    "Adventure and RPG": [], "API and Library": [], "Armor, Tools, and Weapons": [], "Bug Fixes": [], "Cosmetic": [],
    "CreativeMode": [], "Education": [], "Food": [], "Horror": [], "Magic": [], "Map and Information": [], "MCreator": [],
    "Miscellaneous": [], "Performance": [], "Redstone": [], "Server Utility": [], "Storage": [],
    "Technology": ["Automation", "Energy", "Energy, Fluid, and Item Transport", "Farming", "Genetics", "Player Transport", "Processing"],
    "Twitch Integration": [], "Utility & QoL": [],
    "World Gen": ["Biomes", "Dimensions", "Mobs", "Ores and Resources", "Structures"],
    # ours, where CurseForge has no name for what a pack needs to know
    "Decoration": [], "Resource generation": [],
}
OURS = {"Decoration", "Resource generation"}
ADDON_OF = {"ae2": "Applied Energistics 2", "bloodmagic": "Blood Magic", "buildcraftcore": "Buildcraft", "crafttweaker": "CraftTweaker",
            "create": "Create", "farmersdelight": "Farmer's Delight", "forestry": "Forestry", "galacticraft": "Galacticraft",
            "ic2": "Industrial Craft", "integrateddynamics": "Integrated Dynamics", "kubejs": "KubeJS", "refinedstorage": "Refined Storage",
            "thaumcraft": "Thaumcraft", "thermal": "Thermal Expansion", "tconstruct": "Tinker's Construct", "twilightforest": "Twilight Forest"}

DEFINITIONS = {
    "Addons": "Needs another mod to run and builds on it.",
    "Building blocks only": "Every item is a plain block or decoration: no machines (blocks that hold or work on things), no tools, armor, "
                            "food or storage. A pipe or cable that only changes how something looks counts here; one that moves items does not.",
    "Adventure and RPG": "Items you find (chests, mob drops) rather than make: loot, bosses, quests to explore for.",
    "API and Library": "Adds nothing you see; other mods need it.",
    "Armor, Tools, and Weapons": "Gear you hold or wear: pickaxes, swords, armor, bows.",
    "Bug Fixes": "Fixes problems in the game or other mods; adds no content.",
    "Cosmetic": "Changes how the player looks (capes, skins, emotes).",
    "Food": "Things to eat, and kitchen tools to make them.",
    "Magic": "Looks and plays like magic. On this page it is a theme, not a function.",
    "Map and Information": "Shows you information: maps, waypoints, tooltips, overlays.",
    "Performance": "Makes the game run faster or use less memory; adds no content.",
    "Redstone": "Blocks that make or use redstone signals for contraptions.",
    "Storage": "Holds many stacks of many items, or many stacks of one item (chests, drawers, barrels, storage cells, tanks, backpacks). A tool with a slot or two does not count.",
    "Automation": "Does a job without the player: placers, breakers, auto-crafters, routers, importers and exporters.",
    "Energy": "Makes, stores or carries power (FE, J, EU, SU, mana as fuel for machines).",
    "Energy, Fluid, and Item Transport": "Moves things between blocks: pipes, cables, conduits, belts, funnels.",
    "Farming": "Grows plants or raises animals for resources: seeds, crops, saplings, harvesters.",
    "Genetics": "Breeding and traits: bees, trees or animals with genes.",
    "Player Transport": "Moves the player: elevators, teleporters, jetpacks, gliders, vehicles.",
    "Processing": "Machines (or altars, rituals, cauldrons) that turn items into other items: a recipe type that needs a block.",
    "Biomes": "Adds or changes biomes.", "Dimensions": "Adds new dimensions to travel to.",
    "Mobs": "Adds creatures or monsters.", "Ores and Resources": "Ores and raw materials placed in the world.",
    "Structures": "Buildings and ruins placed in the world.",
    "Decoration": "Building and decorative blocks only: they look good but make or do nothing. A mod that is mostly this is decorative.",
    "Resource generation": "Makes raw resources from nothing or from a cheap input over and over: cobble and block generators, ore and mob farms in a block.",
    "Utility & QoL": "Makes playing easier (inventory, sorting, recipe viewers, key bindings) without new content.",
    "Server Utility": "For running a server: backups, permissions, chunk loading.",
}

# Labels for one item (Michael, 2026-12-15). CurseForge lumps some together ("Armor, Tools, and Weapons"); an item is labelled
# with each one on its own, and the group is only a heading. Groups A to Z, each with its labels A to Z.
ITEM_GROUPS = {
    "Adventure and RPG": ["Adventure", "RPG"],
    "Armor, Tools, and Weapons": ["Armor", "Tools", "Weapons"],
    "Building": ["Decoration"],
    "Food": ["Food"],
    "Magic": ["Magic"],
    "Map and Information": ["Information", "Map"],
    "Materials": ["Components", "Raw materials"],
    "Other": ["Horror", "Miscellaneous"],
    "Redstone": ["Redstone"],
    "Resource generation": ["Resource generation"],
    "Storage": ["Storage"],
    "Technology": ["Automation", "Energy", "Energy transport", "Farming", "Fluid transport", "Genetics", "Item transport", "Player Transport",
                   "Processing"],
    "Utility & QoL": ["Quality of Life", "Utility"],
    "World Gen": ["Biomes", "Dimensions", "Mobs", "Ores", "Resources", "Structures"],
}
# One colour per group: every label in a group wears it, so a colour always means the same group.
GROUP_COLORS = {"Adventure and RPG": "#f59e0b", "Armor, Tools, and Weapons": "#ef4444", "Building": "#ec9ac0", "Food": "#facc15",
                "Magic": "#a78bfa", "Map and Information": "#38bdf8", "Materials": "#b08a5a", "Other": "#8a8f98", "Redstone": "#fb7185",
                "Resource generation": "#2dd4bf", "Storage": "#60a5fa", "Technology": "#fb923c", "Utility & QoL": "#94a3b8", "World Gen": "#4ade80"}
# A guess or an older label in CurseForge's lumped names, as the split labels to pre-pick.
SPLIT = {"Adventure and RPG": ["Adventure", "RPG"], "Armor, Tools, and Weapons": ["Armor", "Tools", "Weapons"],
         "Map and Information": ["Information", "Map"], "Utility & QoL": ["Quality of Life", "Utility"],
         "Ores and Resources": ["Ores", "Resources"], "Energy, Fluid, and Item Transport": ["Energy transport", "Fluid transport", "Item transport"]}


def label_group(name: str) -> str:
    """The item-label group a label or a CurseForge name belongs to (Processing -> Technology); mod-only names -> Other."""
    for g, labels in ITEM_GROUPS.items():
        if name == g or name in labels:
            return g
    if name in SPLIT:
        return label_group(SPLIT[name][0])
    p = next((p for p, kids in TREE.items() if name in kids), None)
    return label_group(p) if p else "Other"


def label_colors() -> dict[str, str]:
    """Every label, group and CurseForge name -> its group's colour."""
    names = set(ITEM_GROUPS) | {x for ls in ITEM_GROUPS.values() for x in ls} | set(TREE) | {x for ls in TREE.values() for x in ls} | set(SPLIT)
    return {n: GROUP_COLORS[label_group(n)] for n in names}
DEFINITIONS.update({
    "Adventure": "Found while exploring rather than made: loot, boss drops, keys, treasure.",
    "RPG": "Role-playing game parts: levels, skills, classes, stats, quests to grow a character.",
    "Armor": "Worn to protect the player: helmets, chestplates, leggings, boots, shields.",
    "Tools": "Held to do a job on blocks: pickaxes, axes, shovels, hoes, wrenches.",
    "Weapons": "Held to fight: swords, bows, guns, spears.",
    "Map": "Shows where you are or where things are: maps, minimaps, waypoints, compasses.",
    "Information": "Tells you about things: tooltips, guide books, readouts, probes.",
    "Utility": "Makes a task easier without new content: tool belts, magnets, sorting.",
    "Quality of Life": "Small changes that remove a chore or an annoyance.",
    "Ores": "Ore blocks placed in the world, and what they drop.",
    "Resources": "Other raw resources placed in the world: geodes, crystals, clay, deposits.",
    "Energy transport": "Carries power between blocks: cables, wires, conduits.",
    "Fluid transport": "Moves fluids between blocks: pipes, pumps, hoses.",
    "Item transport": "Moves items between blocks: pipes, belts, funnels, conveyors.",
    "Raw materials": "Gathered from the world, not crafted: logs, dirt, sand, saplings, seeds, raw ores, crystals you mine or grow. The bottom of every recipe chain.",
    "Components": "Made only to make other things: sticks, plates, gears, circuits, alloys.",
    "Horror": "Meant to scare: dark creatures, jump scares, dread.",
    "Miscellaneous": "Fits nowhere else.",
})

# How a mod feels. A parent with kinds (Tech) also matches any of its kinds.
THEME_TREE = {"Adventure / RPG": [], "Cozy": [], "Horror": [], "Magic": [], "Medieval / fantasy": [], "Nature": [], "Questing": [],
              "Tech": ["Modern tech", "Sci-fi", "Steampunk / industrial"], "Vanilla+": []}
THEMES = tuple(t for p, kids in THEME_TREE.items() for t in (p, *kids))
# Mods that keep the game running or make it easier to play, rather than adding things to do. Shown apart from content.
SUPPORT = ("API and Library", "Bug Fixes", "Map and Information", "Performance", "Server Utility", "Utility & QoL")
# Not content, but a mod built for one of them needs it to be there (an AE2 + JEI plugin is an add-on for both).
VIEWERS = {"jei", "emi", "roughlyenoughitems", "jade", "theoneprobe", "kubejs", "crafttweaker"}
PLATFORM = {"minecraft", "neoforge", "forge", "fabricloader", "fabric", "java", "quilt_loader"}
COLORS = {"Technology": "#e0a040", "Automation": "#e0a040", "Energy": "#e0a040", "Processing": "#e0a040", "Farming": "#8fc060",
          "Genetics": "#8fc060", "Player Transport": "#e0a040", "Magic": "#c58cff", "Armor": "#e06060", "Storage": "#6aa7ff",
          "Resource": "#4fbf8a", "World": "#4fbf8a", "Biomes": "#4fbf8a", "Dimensions": "#4fbf8a", "Mobs": "#4fbf8a",
          "Ores": "#4fbf8a", "Structures": "#4fbf8a", "Food": "#f0c060", "Decoration": "#d08fb0", "Redstone": "#e06060",
          "Adventure": "#e07040", "Addons": "#6aa7ff"}

_TOOL_TAGS = ("minecraft:pickaxes", "minecraft:axes", "minecraft:shovels", "minecraft:hoes", "minecraft:swords", "c:tools", "c:armors",
              "minecraft:head_armor", "minecraft:chest_armor", "minecraft:leg_armor", "minecraft:foot_armor", "c:tools/bow", "c:tools/shield")
_DECOR_TAGS = ("minecraft:stairs", "minecraft:slabs", "minecraft:walls", "minecraft:fences", "minecraft:fence_gates", "minecraft:doors",
               "minecraft:trapdoors", "minecraft:wool_carpets", "minecraft:banners", "minecraft:candles", "c:glass_panes", "c:glass_blocks")
_FARM_TAGS = ("c:seeds", "c:crops", "minecraft:saplings", "c:fruits", "c:vegetables")
_MAGIC = re.compile(r"(mana|spell|rune|ritual|arcane|altar|wand|staff|essence|soul|spirit|sigil|tome|grimoire|enchanter|alchem|vis_|"
                    r"thaum|occult|chalk|pentacle|sourcestone|source_jar|incense|totem)")
_MAGIC_COMP = re.compile(r"^(ars_nouveau|irons_spellbooks|malum|theurgy|occultism|thaumaturge|botania|appliedbotanicalmachinery):")
_TRANSPORT = re.compile(r"(pipe|cable|conduit|duct|conveyor|_belt|tube|transfer_node|chute|funnel)")
_STORAGE = re.compile(r"(chest|barrel|drawer|backpack|crate|storage_(block|cell|bus)|_storage$|item_cell|fluid_cell|tank$|shulker_box)")
_AUTOMATION = re.compile(r"(placer|breaker|auto_?craft|crafter|deployer|router|exporter|importer|_interface$|item_collector|vacuum|"
                         r"miner$|quarry|digital_miner|logistic)")
_PLAYER_MOVE = re.compile(r"(^|_)(elevator|teleporter|teleport_pad|jetpack|glider|travel_anchor|translocator|warp_plate|hoverboard)($|_)")
_GENETICS = re.compile(r"(^|_)(gene|genes|genome|dna|apiary|beehive|breeder|gene_sampler|inseminator)($|_)")
_REDSTONE = re.compile(r"(comparator|repeater|piston|observer|sensor|detector|lever$|logic_gate|signal|daylight|"
                       r"redstone_(link|torch|lamp|wire|requester|relay|clock|timer|toggle|controller|contact|latch)|redstone$)")
_ENERGY = re.compile(r"(generator|battery|capacitor|energy_cube|dynamo|solar|turbine|reactor|accumulator|induction|power_cell)")
_BLOCKGEN = re.compile(r"(cobble.*gen|block_gen|mechanical_generator$|igneous|rock_crusher|stone_generator)")
UNITS = (("FE", re.compile(r"\b(FE|RF)(/t)?\b")), ("J", re.compile(r"\bJ(/t)?\b|Joules")), ("EU", re.compile(r"\bEU(/t)?\b")),
         ("SU", re.compile(r"Stress (Impact|Capacity)")), ("Mana", re.compile(r"\bMana\b")), ("Source", re.compile(r"\bSource\b")))
_UNIT_COMP = {"mekanism:energy": "J", "modern_industrialization:energy": "EU", "appliedbotanicalmachinery:mana": "Mana"}
FILLER = {"Decoration", "Adventure and RPG"}       # many items, little to say about what the mod is for


def item_categories(i: dict) -> tuple[list[str], list[str]]:
    """(categories, power units) for one item. Categories are CurseForge leaves (e.g. "Processing", "Mobs") or top-level names.

    ``i``: {id, tags: set, comps: set of component keys, tool, food: bool, tips: [lines], machine_types: int (recipe types it is the
    machine for), ore, spawn_egg, loot_only, blockgen, block: bool, block_entity: bool}"""
    iid, name = i["id"], i["id"].partition(":")[2]
    tags, comps = i.get("tags", set()), i.get("comps", set())
    tips = " ".join(t for t in i.get("tips", []) if not t.startswith(("Total Energy Stored", "EMC")))   # fuel and EMC values, not power use
    out: set[str] = set()
    if i.get("tool") or any(t in tags for t in _TOOL_TAGS) or name.endswith(("_sword", "_helmet", "_chestplate", "_leggings", "_boots", "_bow")):
        out.add("Armor, Tools, and Weapons")
    if i.get("food") or "c:foods" in tags:
        out.add("Food")
    units = sorted({u for c, u in _UNIT_COMP.items() if c in comps} | {u for u, rx in UNITS if rx.search(tips)})
    if units or _ENERGY.search(name):
        out.add("Energy")
    if i.get("machine_types"):
        out.add("Processing")
    if _AUTOMATION.search(name):
        out.add("Automation")
    if _TRANSPORT.search(name) and (i.get("block_entity") or not i.get("block")):    # a pipe block that moves nothing is decoration
        out.add("Energy, Fluid, and Item Transport")
    if any(t in tags for t in _FARM_TAGS) or re.search(r"(seed|sapling|crop|harvester|planter|watering_can|fertili)", name):
        out.add("Farming")
    if _GENETICS.search(name):
        out.add("Genetics")
    if _PLAYER_MOVE.search(name.replace("/", "_")) and "glyph" not in name:
        out.add("Player Transport")
    storage_block = i.get("block_entity") and _STORAGE.search(name)
    if storage_block or "backpack" in name or re.search(r"storage_cell|_cell_\d+k|\d+k_.*cell", name) or "c:chests" in tags or "c:barrels" in tags:
        out.add("Storage")
    if _REDSTONE.search(name) and "ore" not in name:
        out.add("Redstone")
    if i.get("ore") or any(t.startswith(("c:ores", "c:raw_materials")) for t in tags):
        out.add("Ores and Resources")
    if i.get("spawn_egg") or "c:spawn_eggs" in tags:
        out.add("Mobs")
    if i.get("blockgen") or _BLOCKGEN.search(name):
        out.add("Resource generation")
    if not out and (any(t in tags for t in _DECOR_TAGS) or name.startswith(("polished_", "chiseled_", "cut_")) or iid.startswith("mcw")
                    or (i.get("block") and not i.get("block_entity") and not i.get("used_in_other"))):
        out.add("Decoration")                         # a plain block that does nothing and nothing else needs
    if i.get("loot_only") and not out & {"Decoration", "Ores and Resources", "Food"}:
        out.add("Adventure and RPG")
    return sorted(out), units


def magic_look(i: dict) -> bool:
    """A hint for the Magic theme: its name or data reads like magic."""
    return bool(_MAGIC.search(i["id"].partition(":")[2]) or any(_MAGIC_COMP.match(c) for c in i.get("comps", set())))


def purpose(i: dict) -> str | None:
    """'multi-purpose' for a machine that runs several recipe types or a tool that does several jobs; 'single-purpose' for one."""
    n = max(i.get("machine_types", 0), len((i.get("jobs") or [])))
    return None if n == 0 else ("multi-purpose" if n > 1 else "single-purpose")


def parent(cat: str) -> str:
    return next((p for p, kids in TREE.items() if cat in kids), cat)


_DESC = (("Performance", re.compile(r"(performance|optimi[sz]|fps|lag|memory usage|faster load)", re.I)),
         ("Map and Information", re.compile(r"(minimap|world ?map|waypoint|tooltip|information|hud|shows? (you|the))", re.I)),
         ("Bug Fixes", re.compile(r"\b(fix(es)?|bug)\b", re.I)),
         ("Utility & QoL", re.compile(r"(inventory|sorting|search|recipe viewer|jei|keybind|config|menu|quality of life|convenien)", re.I)),
         ("Server Utility", re.compile(r"(backup|permission|chunk ?load|server)", re.I)),
         ("API and Library", re.compile(r"(library|\blib\b|\bapi\b|framework|dependency|core mod|shared code)", re.I)))


def mod_categories(item_cats: list[list[str]], *, items: int, addons: int = 0, description: str = "", name: str = "",
                   biomes: int = 0, structures: int = 0, entities: int = 0, dimensions: int = 0, requires: list[str] | None = None,
                   magic_items: int = 0) -> dict:
    """{"adds": [{name, count, share, source}], "decorative_only": bool, "theme_hints": [..]} for one mod."""
    c = Counter(x for cats in item_cats for x in cats)
    out = [{"name": k, "count": n, "share": round(n / max(items, 1), 3), "source": "items"} for k, n in c.items()]
    for k, n in (("Biomes", biomes), ("Structures", structures), ("Mobs", entities), ("Dimensions", dimensions)):
        if n and k not in c:
            out.append({"name": k, "count": n, "share": None, "source": "world"})
    if items == 0 and not out:
        text = f"{name} {description}"
        found = [k for k, rx in _DESC if rx.search(text)]
        if addons and "API and Library" not in found:
            found.insert(0, "API and Library")
        out += [{"name": k, "count": 0, "share": None, "source": "add-ons need it" if k == "API and Library" and addons else "description"}
                for k in found[:2]]
    addon = sorted({ADDON_OF.get(m, m) for m in requires or []})
    for a in addon:
        out.append({"name": "Addons", "of": a, "count": 0, "share": None, "source": "requires " + a})
    major = [o for o in out if o["source"] != "items" or o["count"] >= min(3, items)]   # ignore a stray item or two
    major.sort(key=lambda o: (o["source"] != "items", o["name"] in FILLER, -(o["count"] or 0)))
    function = [o for o in major if o["source"] == "items" and o["name"] not in FILLER]
    decorative = items >= 5 and c.get("Decoration", 0) >= 0.7 * items and not any(o["count"] >= 0.1 * items for o in function)
    hints = []
    if magic_items >= max(3, 0.15 * items):
        hints.append("Magic")
    tech = sum(c.get(k, 0) for k in ("Energy", "Processing", "Automation", "Energy, Fluid, and Item Transport"))
    if tech >= max(3, 0.1 * items):
        hints.append("Tech")
    return {"adds": major, "decorative_only": decorative, "theme_hints": hints}


def color(cat: str) -> str:
    return next((v for k, v in COLORS.items() if cat.startswith(k)), "#8a8f98")


# What a config setting changes, from its key and description. First match wins; true/false values are switches.
TUNES = (("Speed", re.compile(r"(speed|tick|rate|delay|interval|cooldown|duration|time)", re.I)),
         ("Power use", re.compile(r"(energy|\bfe\b|_fe|power|\brf\b|consum|usage|stress|fuel)", re.I)),
         ("Storage", re.compile(r"(capacity|storage|buffer|stored|tank|slots?\b)", re.I)),
         ("Output", re.compile(r"(output|count|amount|yield|multiplier|chance|drops?\b|per_?(op|cycle|tick))", re.I)),
         ("Reach", re.compile(r"(range|radius|area|distance|reach)", re.I)),
         ("Cost", re.compile(r"(cost|price|xp|experience)", re.I)))


def tunes(key: str, value: str = "", comment: str = "") -> str:
    """Speed, Power use, Storage, Output, Reach, Cost, On/off or Other for one config setting."""
    if str(value).strip().lower() in ("true", "false"):
        return "On/off"
    for text in (comment or "", key.split(".")[-1]):                 # the mod's own description says it best
        for name, rx in TUNES:
            if rx.search(text):
                return name
    return "Other"
