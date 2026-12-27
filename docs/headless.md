# Headless captures

Run a dedicated NeoForge server with a chosen set of mods plus the Pack Forge mod, let the mod write its capture, stop the server,
and compare runs: what each mod adds on its own, and what only appears when mods are together. Nobody plays.

What a server run captures (no client needed): worldgen (ore veins with height and biomes, structures and where they place, dimensions), villager trades, enchantments, potions and effects, a registry dump, mods and dependencies, recipes, loot tables and loot modifiers, tags, advancements,
biomes with mob spawns, entity types, items, blocks, fluids, fuel, EMC (if ProjectE), generators, every config file. It skips what
needs a client: JEI (categories, catalysts, runtime recipes), key bindings, tooltips.

## Steps (all in the Pack Forge repo)

1. `make mod-build` (the jar must be built).
2. `make headless-setup` once. It downloads the NeoForge installer for the pack's version (read from the Prism instance) and
   installs a server in `workspace/headless/server/`. Needs Java 21 (it finds the one Gradle downloaded, or pass PACKFORGE_JAVA).
3. `make headless-mods` lists the mods in the pack's mods folder (ids, versions, bundled jar-in-jar mods).
4. A series, for example each mod alone:
   `make headless-series MODS=create,ae2,mekanism MODE=each EULA=1`
   `EULA=1` means you accept the Minecraft EULA (https://aka.ms/MinecraftEULA) for these server runs; without it servers stop at
   the EULA screen. Modes: `each` (baseline plus every mod alone), `cumulative` (add one at a time), `pairs` (each alone plus every
   pair, for the "only when together" list), `all` (baseline plus every mod in the pack). A mod's required dependencies are pulled in
   automatically; a missing one fails that run with the reason. `CONFIG=1` copies the pack's config, defaultconfigs and kubejs into each run.
5. `make headless-summary` or the Mod Impact page in Pack Forge.

Runs are resumable: finished ones are skipped unless you pass `--force` to `python3 -m headless`.
Each run starts a server in `workspace/headless/runs/<name>/`. Its results (the capture, `server.log`, any crash reports) go to `workspace/<pack>/headless/<name>/`, and the server folder is then deleted; a failed run keeps it, to look at.

## Trying a setting (config experiments)

Change a config value for one run and see what it does to the data, compared with a control run that has the original value:

    make headless-run MODS=cobblegengalore NAME=control CONFIG=1 EULA=1
    python3 -m headless run --pack liminal --name tick10 --mods cobblegengalore --with-config --accept-eula \
        --set "config/cobblegengalore-common.toml:tickRate=10" --control control
    python3 -m headless sweep --pack liminal --mods createcobblestone --with-config --accept-eula \
        --sweep "config/createcobblestone-common.toml:common.generatorStress=4|8|16"

The Mod Impact page lists each run with the setting changed and what moved (ids added or removed) versus its control. This sees what
shows up in the data (recipes, loot, tags, registries, spawns). Behaviour that only exists while the game runs (how fast a machine
works, what a generator outputs) is not in the data: for those use `/packforge probe` in a loaded world, or read the setting's comment
on the Configs page.

## What can change what

| To change | Lever |
|---|---|
| A number a mod exposes (speeds, capacities, energy use, tick rates) | the mod's config file: see the Configs page |
| Recipes, tags, loot tables, advancements, worldgen, biome spawns | a datapack (kubejs/data/... works) or a KubeJS script; Pack Forge writes recipes as a script and loot overrides as data files |
| Items given at login, welcome messages | KubeJS (`PlayerEvents.loggedIn`) or the mod that gives them; `login.json` shows what actually arrives |
| Behaviour with no setting and no data (how a machine works) | a mod change, or KubeJS events if the addon mod exposes them |

## Starting a whole pack

The quickest check after mods change: does the pack start, in a brand-new world, with no new errors? On 23 December 2026 all four packs did
this in 25 to 53 seconds each. The client takes two to three minutes, and an old world adds thousands of errors about mods that left.

- Leave out client-only mods. Sodium stops a server from starting. The pack files mark them `side = "client"`.
- Use the headless server for: does it start, recipes, tags, loot, configs, errors, anything a script can place and check.
- Use the real game for: JEI, menus, tooltips, looks, and playing by hand.
- The world here is a normal one, not the pack's own start.

## Reading a run's log

Each run keeps its `server.log`. The Mod Impact page shows the server start time and the warning and error counts per run (hover the
count for the first error lines). Counts skip the offline-mode notices every run prints. Lines are attributed to a mod by logger name or by
the namespace in the message, so a recipe that fails to parse is blamed on the mod whose recipe it is.

## Automatic snapshots

When a capture ends (client or server) the mod copies `config/ftbquests`, `kubejs`, `defaultconfigs` and `datapacks` into
`snapshots/auto-<name>`, replacing the last automatic copy; `make mod-collect` picks them up. Turn it off with `snapshots=false`.
Headless runs only have these folders when you pass `--with-config`.

Trade lists are code, so the mod samples real villagers (48 per profession) and some rare trades can be missed. They are in `trades.json` but
left out of the mod-diff columns for that reason.

## Overnight

    make headless-overnight EULA=1 JOBS=2

Runs a baseline, then every mod in the folder on its own (one run per jar, with its required dependencies), then every pair of mods whose
recipes use each other's items or tags (`--min-links 3` by default; in Liminal about 170 pairs with 3 or more shared recipes). It skips runs
that already finished, so it can be stopped and started again. It uses `caffeinate` so the Mac stays awake. Runs take 15 to 40 seconds
without trades; each server needs roughly 3 GB, so keep JOBS at 2 or 3. All pairs of 339 mods would be 57,000 runs, which is why only
related pairs run. Results are in the Mod Impact page and `make headless-summary`.

Villager trades are off by default (`trades=false`): map trades search for structures and froze a client for over 3 minutes. Turn them on
with `--with-trades` for headless runs, or `/packforge dump trades` in game.
