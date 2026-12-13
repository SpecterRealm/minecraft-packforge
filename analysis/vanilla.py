"""Vanilla tag members and tag-name singulars for the item graph.

Copied from cp-verdant packs/liminal/scripts/series-reach.py (cp-verdant main 371c210) when the engine
moved out of cp-verdant (PF-4): vanilla tags are not in any mod jar, so they are engine data, not pack data.
series-reach.py keeps its own copy; nothing keeps the two in step.
"""


SINGULAR = {
    "ingots": "ingot", "nuggets": "nugget", "dusts": "dust", "gems": "gem", "plates": "plate", "rods": "rod",
    "gears": "gear", "wires": "wire", "ores": "ore", "raw_materials": "raw", "storage_blocks": "block",
    "crystals": "crystal", "shards": "shard", "seeds": "seeds", "dyes": "dye", "foods": "", "buckets": "bucket",
}


# Vanilla tags are not in any mod jar. Item ids (or name suffixes starting with "*") for the ones recipes use most.
VANILLA_TAGS = {
    "minecraft:stone_crafting_materials": ["minecraft:cobblestone", "minecraft:cobbled_deepslate", "minecraft:blackstone"],
    "minecraft:stone_tool_materials": ["minecraft:cobblestone", "minecraft:cobbled_deepslate", "minecraft:blackstone"],
    "minecraft:coals": ["minecraft:coal", "minecraft:charcoal"],
    "minecraft:smelts_to_glass": ["minecraft:sand", "minecraft:red_sand"],
    "minecraft:sand": ["minecraft:sand", "minecraft:red_sand"],
    "minecraft:soul_fire_base_blocks": ["minecraft:soul_sand", "minecraft:soul_soil"],
    "minecraft:iron_ores": ["minecraft:iron_ore", "minecraft:deepslate_iron_ore"],
    "minecraft:gold_ores": ["minecraft:gold_ore", "minecraft:deepslate_gold_ore", "minecraft:nether_gold_ore"],
    "minecraft:copper_ores": ["minecraft:copper_ore", "minecraft:deepslate_copper_ore"],
    "minecraft:diamond_ores": ["minecraft:diamond_ore", "minecraft:deepslate_diamond_ore"],
    "minecraft:redstone_ores": ["minecraft:redstone_ore", "minecraft:deepslate_redstone_ore"],
    "minecraft:lapis_ores": ["minecraft:lapis_ore", "minecraft:deepslate_lapis_ore"],
    "minecraft:coal_ores": ["minecraft:coal_ore", "minecraft:deepslate_coal_ore"],
    "minecraft:emerald_ores": ["minecraft:emerald_ore", "minecraft:deepslate_emerald_ore"],
    "minecraft:anvil": ["minecraft:anvil", "minecraft:chipped_anvil", "minecraft:damaged_anvil"],
    "minecraft:wooden_slabs": ["*_slab:planks"],
    "minecraft:wooden_stairs": ["*_stairs:planks"],
    "minecraft:wooden_fences": ["*_fence:planks"],
    "minecraft:wooden_buttons": ["*_button:planks"],
    "minecraft:wooden_pressure_plates": ["*_pressure_plate:planks"],
    "minecraft:trapdoors": ["*_trapdoor"],
    "minecraft:doors": ["*_door"],
    "minecraft:fences": ["*_fence"],
    "minecraft:fence_gates": ["*_fence_gate"],
    "minecraft:logs": ["*_log", "*_stem", "*_wood", "*_hyphae"],
    "minecraft:logs_that_burn": ["*_log", "*_wood"],
    "minecraft:planks": ["*_planks"],
    "minecraft:leaves": ["*_leaves"],
    "minecraft:saplings": ["*_sapling"],
    "minecraft:wool": ["*_wool"],
    "minecraft:flowers": ["*_tulip", "dandelion", "poppy", "blue_orchid", "allium", "azure_bluet", "oxeye_daisy", "cornflower", "lily_of_the_valley", "sunflower", "lilac", "rose_bush", "peony"],
    "minecraft:dirt": ["minecraft:dirt", "minecraft:grass_block", "minecraft:podzol", "minecraft:coarse_dirt", "minecraft:mycelium", "minecraft:rooted_dirt", "minecraft:moss_block", "minecraft:mud"],
    "minecraft:terracotta": ["*_terracotta", "minecraft:terracotta"],
    "minecraft:beds": ["*_bed"],
    "minecraft:boats": ["*_boat"],
    "minecraft:fishes": ["minecraft:cod", "minecraft:salmon", "minecraft:tropical_fish", "minecraft:pufferfish"],
    "minecraft:wool_carpets": ["*_carpet"],
}


