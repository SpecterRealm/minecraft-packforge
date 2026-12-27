"""Words and acronyms Pack Forge uses, each defined once (Michael, 2026-12-15: every acronym is defined).

TERMS: (term, what it stands for or "", what it means). Kept A to Z by term; a test checks that, and that each is defined."""
from __future__ import annotations

TERMS = (
    ("AE2", "Applied Energistics 2", "A tech mod that stores items as data in a network of drives and cells, and crafts automatically."),
    ("Age", "", "A stage of a pack, like the Stone Age or the Machine Age. An opener starts it; an item belongs to the age of the latest opener it needs. Each quest chapter sits in one age."),
    ("API", "Application Programming Interface", "Code one mod offers so other mods can work with it. An API or library mod adds nothing you see."),
    ("Category", "", "What a mod or item does, from CurseForge's list plus a few of our own (Decoration, Resource generation, Materials). Items are labelled one category at a time; mods earn theirs from their items."),
    ("CF", "CurseForge", "The biggest site for Minecraft mods and modpacks."),
    ("EMC", "Energy-Matter Covalence", "ProjectE's value for an item: what it costs to make by transmutation."),
    ("EU", "Energy Units", "Industrial Craft's power unit."),
    ("FE", "Forge Energy", "The common power unit most mods share (the same as RF)."),
    ("FPS", "Frames Per Second", "How smoothly the game draws; performance mods raise it."),
    ("HUD", "Heads-Up Display", "Information drawn over the game screen: health, hotbar, minimap."),
    ("ID", "Identifier", "A thing's name in the game's data, namespace:path, like ae2:certus_quartz_crystal."),
    ("JEI", "Just Enough Items", "The in-game recipe viewer: look up how to make or use any item."),
    ("KubeJS", "Kube JavaScript", "A mod that lets a pack change recipes, tags and loot with scripts. Pack Forge exports its edits as KubeJS scripts."),
    ("Layer", "", "Steps from raw materials (the older word, still on some pages): raw items are layer 0, and a recipe's result is one more than its deepest input. A cost figure, not a place in the progression."),
    ("MC", "Minecraft", "The game."),
    ("Namespace", "", "The part of an id before the colon (ae2 in ae2:certus_quartz_crystal): usually the mod that adds it. Shared tags use c."),
    ("NBT", "Named Binary Tag", "Extra data saved on an item or block, like an enchantment or a stored energy level."),
    ("Opener", "", "An item that opens an age: make it and the age is open. Different mods can each have one, so there is more than one way in."),
    ("Path", "", "One way through the ages (Mechanical, Magic, Lab). Paths can fork, rejoin or end; an age opens once enough paths have an opener into it."),
    ("QoL", "Quality of Life", "Small changes that make playing easier without adding new content."),
    ("RF", "Redstone Flux", "An older name for the power unit FE replaced; the two are the same."),
    ("RPG", "Role-Playing Game", "A game where you grow a character: levels, skills, classes, stats."),
    ("Steps", "", "How many crafts, smelts or machine runs an item is from raw materials. It measures cost; the age says where an item belongs."),
    ("Tag", "", "A named group of items a recipe accepts as any of these, written #namespace:path (#c:ingots takes any ingot)."),
    ("Theme", "", "How a mod feels (Tech, Magic, Cozy...), set by you. Different from a category, which is what it does."),
    ("Tier", "", "The older word for an age. The milestones file still stores ages as tiers (t0, t1...)."),
    ("XP", "Experience Points", "What the player earns and spends on enchanting and repairs."),
)


def terms() -> list[dict]:
    return [{"term": t, "stands_for": f, "meaning": m} for t, f, m in TERMS]
