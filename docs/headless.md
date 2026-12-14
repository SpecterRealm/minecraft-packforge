# Headless captures

Run a dedicated NeoForge server with a chosen set of mods plus the Pack Forge mod, let the mod write its capture, stop the server,
and compare runs: what each mod adds on its own, and what only appears when mods are together. Nobody plays.

What a server run captures (no client needed): mods and dependencies, recipes, loot tables and loot modifiers, tags, advancements,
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
Each run keeps its folder in `workspace/headless/runs/<name>/` (with `server.log`); results go to `workspace/<pack>/headless/<name>/`.
