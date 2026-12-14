# JEI dump add-on (sketch)

Goal: get from JEI what the recipe files cannot tell us: which machine each recipe category is made in, and the
recipes mods build in code (Silent Gear casks, parts and filled repair kits, and the like).

## What Liminal ships

- JEI `jei-1.21.1-neoforge-19.76.1.484` (NeoForge 21.1.268, Minecraft 1.21.1). No EMI or REI.
- Also `jei-recipe-pins`, `jei-tag-groups`, `ae2-jei-integration`, and KubeJS (which can hide or add JEI entries but cannot read them).
- Our capture today (`capture/export/zz_lab_export.js`) is a KubeJS server script on a headless server. JEI never loads there.

## How JEI knows

1. Recipe files: JEI reads the synced recipe list and wraps each recipe type in a category.
2. Each mod's JEI plugin (`IModPlugin`) registers its categories, its catalysts (the machines shown on a category) and
   any recipes it builds in code (`registerRecipes`), which never pass through the recipe list.

JEI has no export of its own. The way to read it is our own plugin: JEI calls `onRuntimeAvailable(IJeiRuntime)` once
everything is registered, and the runtime exposes the recipe manager.

## The add-on

A small NeoForge mod (`packforge-jei-dump`), one class annotated `@JeiPlugin`, about 150 lines of Java:

- `onRuntimeAvailable`: for every recipe category (`IRecipeManager.createRecipeCategoryLookup()`), write its recipe type
  uid, title, recipe class name, and its catalysts (`createRecipeCatalystLookup(type)`).
- For each category, for each recipe (`createRecipeLookup(type)`), build the layout
  (`IRecipeManager.createRecipeLayoutDrawable`) and read `getRecipeSlotsView()`: slots with role INPUT, OUTPUT or CATALYST
  give item and fluid ingredient lists (alternatives per slot). This works for runtime recipes that have no recipe file.
  Data recipes are skipped unless a flag asks for them, since we already have them.
- Write `jei.json` next to `current.json` and quit the game (or stop and let capture-finish close it).
- Runs only when the system property `packforge.jei.dump=<path>` is set, so a normal game never writes anything.

Method names above are from the JEI plugin docs and need checking against the 19.76 javadoc before writing code.

### Output

```json
{"schema": 1, "jei": "19.76.1.484",
 "categories": [{"uid": "silentgear:compound_part", "type": "silentgear:compound_part", "title": "Compound part",
                 "catalysts": ["silentgear:crafting_station"], "recipes": 77}],
 "runtime": [{"category": "silentgear:casting", "inputs": [["fluid:silentgear:molten_iron"], ["silentgear:cast"]],
              "outputs": [["silentgear:iron_ingot"]], "catalysts": ["silentgear:casting_table"]}]}
```

## Where it plugs in

- Delivery: `make capture-install` (Prism dev instance route) copies the jar into `mods/` and sets the property;
  `make capture-finish` removes it and moves `jei.json` into `capture/`. Needs a client, so one throwaway single-player world.
- Machines view: a category with catalysts becomes a station answer with source "jei" (confirmed), above the guess and below your own.
- Depth: `runtime` recipes join the recipe list in `layering/depth.compute_depths`, so a filled repair kit or a cast gets a depth.
- Mapping view: items made only by runtime recipes leave the burn-down list.

## Costs and risks

- Needs a Java 21 build (this machine has 17; Gradle can fetch a toolchain) and a NeoForge ModDevGradle project.
- JEI's API changes between majors; pin to 19.x and re-test when the pack updates JEI.
- Some mods build runtime recipes lazily when you open the category; if so, also call the category's setup or open it via the runtime.
- Layout drawables are client-side; running in the game with a world loaded is required.
- One day of work to a first dump, plus integration.

## First step

Prove the dump on the real instance before wiring anything: build the jar, run it once, and look at `jei.json` for
`silentgear:*` and `theurgy:*` categories.

## Status

Built: `mod/` is the Pack Forge game mod (NeoForge 1.21.1, id `packforge`, client side). `make mod-build` builds the jar
(Gradle fetches Java 21 itself). It has an exporter framework (`export/Exporters`) and two exporters, `jei` and `keybindings`.

```
make mod-build
make mod-install PACK=liminal EXIT=1   # jar + config/packforge.properties into the dev instance
# start the instance, open a throwaway single-player world; the dump runs once JEI is ready and the game quits
make mod-collect PACK=liminal          # copies the instance's packforge/*.json to workspace/liminal/capture/mod/
make mod-remove PACK=liminal
```

In game: `/packforge list`, `/packforge dump jei`. Not yet run against the real pack; the JEI calls compile against 19.76.1.484
but their behaviour (and whether Silent Gear's runtime recipes show up) is unverified.

## The game mod as a stay-in-the-pack recorder

Leave `packforge-*.jar` in the pack while you develop. Once per game session, about five seconds after you join a world, it captures
everything and says `Capture done` in chat. The game keeps running. Files land in `<game folder>/packforge/`; copy them into
Pack Forge with `make mod-collect PACK=<pack>` (Pack Forge repo). Settings are in `config/packforge.properties`
(`auto=all`, `exit=false`, `delay`, `out`, `jei.data`); the mod writes the file with defaults the first time.

| Exporter | File | What |
|---|---|---|
| jei | jei.json | recipe categories, catalysts (machines), recipes mods build in code |
| keybindings | keybindings.json | every binding: key, modifier, context, category |
| fuel | fuel.json | burn time per fuel and smelts per item |
| fluids | fluids.json | density, temperature, viscosity, light, bucket |
| items | items.json | stack size, durability, rarity, default data components (food, tool, energy, ...) |
| blocks | blocks.json | hardness, blast resistance, light, has a block entity |
| tooltips | tooltips.json | every item's tooltip text as shown in a world (speed modifiers, FE use, capacities) |
| generators | generators.json | Cobblegen Galore tier modifiers and cycle length |
| loot | loot.json | every loot table as loaded (needs a single-player world) |
| advancements | advancements.json | every advancement with parent, criteria, rewards (single-player world) |
| tags | tags.json | resolved item, block, fluid and entity tags |
| configs | configs.json | every text file in config/ and defaultconfigs/, keyed by path (machine energy and speeds live here) |
| mods | mods.json | every loaded mod: version, jar, dependencies with version ranges |
| biomes | biomes.json | every biome: climate and mob spawn lists (single-player world) |
| entities | entities.json | every entity type: category, size, fire immunity |
| lootmods | lootmods.json | NeoForge global loot modifiers as loaded (single-player world) |
| emc | emc.json | ProjectE EMC value per item (only if ProjectE is installed) |

Commands (type in game): `/packforge all`, `/packforge dump <exporter>`, `/packforge probe` (look at a machine: its stored
energy, fluid tanks, inventory and saved data go to probes.json), `/packforge note <text>` (a line with your position and held
item, to notes.json), `/packforge snapshot quests|config|kubejs|defaultconfigs|datapacks` (copies that folder to
`packforge/snapshots/<time>-<what>/`, so you can pull the quest book as it is right now). Remove the jar before release.

Not done yet: generator and cobblestone-generator throughput (needs a timed probe in a loaded world), reading fuel/EMC/fluids
into the depth calculation, and the Pack Forge pages for them.

Cobblegen Galore output (read from the mod's code): every `tickRate` ticks (config, default 20) a generator makes
floor(result count x tier modifier x recipe `speed`) items, up to one stack, and pushes them into the inventory above it.
Stone is modifier 1; the other tiers come from generators.json.
