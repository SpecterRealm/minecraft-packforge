# analysis

The Pack Forge analysis engine. It moved here from cp-verdant `tools/cp-analysis` (PF-4); the pack data it reads stays in cp-verdant. The examples below run from the **cp-verdant root** with `PACKFORGE` pointing at this repository (for example `PACKFORGE=../minecraft-packforge`). The engine finds cp-verdant itself only for the defaults it reads from there (the candidate lane map and the FTB Quests chapter reader): `CP_VERDANT_ROOT`, else `~/Projects/specterrealm/minecraft-modpack-cp-verdant`.

Item graph analysis for Colony Protocol packs. Reads a schema 3 capture snapshot.

| Command                                                                                                                                | What it does                                                                                                                    |
| -------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| `orphans <snapshot>`                                                                                                                   | Items with no recipe output and no loot source (CP-441)                                                                         |
| `trace <snapshot> <item>`                                                                                                              | Trace an item back to raw sources (CP-441)                                                                                      |
| `tiers-propose <snapshot> --pack <p> [--out f]`                                                                                        | Suggest tier milestones from the first reachable graph layers (CP-442)                                                          |
| `tier-violations <snapshot> <milestones.json> <chapters-dir>`                                                                          | Flag quests whose task or reward items need a later tier than their chapter (CP-442)                                            |
| `coverage <milestones.json> <mod-assignment.json> [--mods-dir d] [--thin n] [--strict]`                                                | Tier x lane grid per pack (Verdant, Elysian, Influx, Liminal) with empty and thin cells flagged (CP-474)                        |
| `mod-edges <snapshot> [--mod <ns>]... [--top n]`                                                                                       | Integration edges in and out of each mod, shared c: tags and owned recipes and loot tables (CP-507)                             |
| `candidates <database.md> <mods-dir> --milestones m.json --assignment a.json [--lane-map f] [--thin n] [--availability] [--packwiz p]` | Database mods that are not in the pack, those that would fill an empty or thin grid cell first (CP-461)                         |
| `purpose [snapshot] [--rules f] [--out dir]`                                                                                           | One row per captured item with a rule-based purpose; writes `purpose.csv` and `purpose-summary.md` beside the snapshot (CP-527) |
| `load-report --file latest.log [--file ...] [--loki-url U --session S] [--assignment a.json] [--top n]`                                | Startup time per phase, errors and warnings per mod, ranked cost table; several sessions are compared (CP-535)                  |
| `layers <snapshot> [--stations f] [--milestones m.json] [--item id] [--sample n] [--json]`                                            | Capability layers from hand-collected items up: stations and tool levels open each next layer; optional tier cuts (CP-642)      |

Add `--json` before the command for JSON output.

## Milestones file (tier x lane grid)

cp-verdant `packs/<pack>/milestones/<pack>.json`. Tiers are rows (what the player can do), ordered; `lanes` are columns. Mechanical feeds Verdant, Magic feeds Elysian, Biological / Lab feeds Influx; Combat / Exploration is a shared activity lane (`pack: null`, `all_packs: true`): it feeds every sub-pack, so it is one of every pack's own lanes and is flagged in each pack's grid; it never gates. Liminal holds all four. A tier has `chapters` (chapter file stems, globs allowed) for the violation check, `shared` entries that count in every lane that takes them (a lane opts out with `shared: false`), and `cells`, a lane id mapped to that lane's entries. A bridge item may sit in two lanes. `lane_neutral: true` (tier 0) is never flagged.

Every entry is tagged (`{"item", "kind", "note"?}`; a bare item id means a gate):

- `gate`: progression needs it. It sets the tier of the items that depend on it and `tier-violations` uses it.
- `activity`: fills the lane's cell for coverage (something to do at that tier) but is never a requirement. A boss or gateway drop is a gate only when its sole source is that fight and a recipe on the main path needs it; otherwise it is an activity.

A flat `milestones` list per tier is still read (the form `tiers-propose` writes), as gates without a lane. An item's tier is the lowest tier it can be made at: cheapest recipe, latest ingredient slot, earliest alternative; a gate item is at least its own tier. `status` is `proposed` until Mike signs off, then `confirmed`; reports from a `proposed` file are marked PROVISIONAL. The Liminal grid is `confirmed` (Mike, 11 Dec 2026, CP-490).

## Capability layers (CP-642)

`layers` places every item in the first layer a player can reach it, starting from nothing. It is the first slice of the tier engine (CP-641): crafting is the gate, so when a recipe changes, its items move layer on the next run.

- **Layer 0** is what you collect by hand: the drops of world blocks that need no tool.
- **Layer N+1** is every item newly craftable or mineable with the items and capabilities held after layer N. A capability gained in layer N takes effect in layer N+1. The loop stops when a layer adds nothing; items never reached are listed as unreachable.
- **Capabilities** are of two kinds for now:
  - a **station**, a block a recipe type needs. Once it is made, every recipe of that type opens. `minecraft:crafting_shaped` and `crafting_shapeless` recipes that fit 2x2 (at most two rows of two, or four ingredients) need no station; larger ones need `minecraft:crafting_table`.
  - a **tool level**: wood, stone, iron, diamond, netherite. A block in `minecraft:mineable/pickaxe` needs at least wood; `*:needs_<level>_tool` raises that to the level, and `*:incorrect_for_<level>_tool` to the level above. Axe, shovel and hoe blocks drop by hand. Reaching a level opens those blocks and their drops.
- A block counts as found in the world when it has a loot table and either no recipe makes the block item, or it is listed in `stations.json`: by id under `world_block_ids` (clay, melon, glowstone, snow block and other natural blocks that vanilla also crafts) or through a tag under `world_block_tags` (natural stone such as andesite and granite). A crafted block in neither, such as a placed crafting table or a bookshelf, is not a world source, whatever it drops. What a block drops cannot decide this: clay drops clay balls or, with silk touch, itself, just as a bookshelf drops books or itself. Worldgen is not in the snapshot, so this is a rule of thumb.
- Not modelled yet (listed under `gaps` in `--json`): loot conditions (silk touch, chance), mob drops, dimension access, fluids and machine power.

**`stations.json`** (hand-edited) maps a recipe type to its station alternatives under `recipe_types`, and a tool level to the items that grant it under `tool_levels`. `world_block_tags` lists the block tags of natural blocks (vanilla base stone, dirt, sand, logs, leaves, terracotta and the `c:` ores, stones, sands, gravels, netherrack, obsidian and end stone tags), and `world_block_ids` lists natural blocks no such tag holds that a recipe also makes (clay, melon, glowstone, snow block, packed and blue ice, amethyst, dripstone, bone block, sandstone, red sandstone, prismarine). Add a mod's natural-block tag or block id there when its stone or its drops land late. A value is a list of alternatives, any one of which is enough. An alternative is an item id, a `#tag`, an id glob with `*` (`exdeorum:*_sieve`), or a list of parts that are all needed (`["create:mechanical_mixer", "create:basin"]`). `[]` means the type needs no station. A type not in the file is reported with its recipe count and its recipes are not used, so the map can be filled in from the report. Recipes whose ingredients the reader cannot find are reported the same way. It is seeded with the vanilla types and the Liminal types with the most recipes in `packs/liminal/docs/recipe_data.json`.

**Cuts** are the tier lines, drawn by hand. They live in cp-verdant `packs/<pack>/milestones/<pack>.json`, the one hand-edited decisions file, as an optional list: `"cuts": [{"tier": "t0", "layer": 0}, {"tier": "t1", "layer": 4}]`. A tier runs from its cut's layer up to the next cut; layers before the first cut have no tier. Each `tier` must be a tier id in the file and each layer is used once. With `--milestones`, the report shows each layer's tier and `--json` gives each item's tier; without it, layers only.

Output: text lists each layer with the capabilities gained in it, its item count and sample items (`--sample`), then the unreachable items and the unmapped recipe types. `--json` (before or after `layers`) gives `items` (item to layer and tier), `layers` (per layer: tier, count, sample and capabilities), `unreachable`, `unmapped_types` and `unreadable_recipes`. `--item <id>` explains one item: the block and pickaxe it was mined with, or the recipe, its station (with the layer it was gained) and the input chosen for each slot with its layer. It exits 1 for an unreachable item.

```
python3 $PACKFORGE/analysis layers packs/liminal/capture/current.json --milestones packs/liminal/milestones/liminal.json
python3 $PACKFORGE/analysis layers packs/liminal/capture/current.json --item minecraft:iron_ingot
```

## Mod assignment and coverage

`tools/series/mod-assignment.json` has one entry per mod file in `packs/liminal/mods` (key: file stem). Placement is per feature, not per mod: `entries` lists `{lane, tier, kind, item}`, so a mod can sit in several tiers (Twilight Forest's entry items early, its boss drops later). A mod without `entries` has `lanes` and `tiers` `"undecided"` (or a `lanes` x `tiers` list). Also per mod: `packs` (the sub-packs it goes into, `[]` for Liminal only, or `"undecided"`), `role` (`core`, `gap`, `flair`, `undecided`), `ids` (mod ids), `quest_tiers` (information only) and `decision` where CP-405 has one. CP-405 decisions update it as they are made.

`coverage` prints each pack's grid. A cell reads `entries(activities)+mods+candidates`: grid entries, mods assigned to the pack, and candidates (mods whose sub-pack is undecided, counted in the pack their lane feeds). EMPTY is 0 and THIN is under `--thin` (default 3). A sub-pack is flagged in its own lane and in any `all_packs` lane (Combat); Liminal in every lane. The exit code is 1 when the assignment and the mods folder differ or a mod names an unknown lane or tier, and with `--strict` when any cell is flagged.

Run from the cp-verdant root (`python3 $PACKFORGE/analysis` puts the packforge root on the path and runs the package):

```
python3 $PACKFORGE/analysis coverage packs/liminal/milestones/liminal.json tools/series/mod-assignment.json --mods-dir packs/liminal/mods
python3 $PACKFORGE/analysis --json tier-violations packs/liminal/capture/current.json packs/liminal/milestones/liminal.json packs/liminal/config/ftbquests/quests/chapters
```

`mod-edges` counts recipes per mod pair from the snapshot (a recipe is owned by its id namespace and its type namespace, and counts once per partner mod). "In" is the mod's recipes that use another mod's items, "out" is other mods' recipes that use its items; tag ingredients resolve through the snapshot's item tags and are also counted as `via tag`. Vanilla is left out of the rankings and shown as a count. A key whose name contains `input` or `ingredient` is read as consumed and one containing `output` or `result` is skipped, which covers the Mekanism, Modern Industrialization and Oritech recipe shapes. In `--json`, recipes with a `minecraft:` type (crafting, smelting) are owned by `minecraft` too, so most mods' `edges_out` carry a large `minecraft` entry: that is vanilla crafting using the mod's items, not a partner mod. With several `--mod` the text adds a pair table; `--json` carries every mod and every partner. Head-to-head for CP-443 (run on the machine that holds the snapshot):

```
python3 $PACKFORGE/analysis mod-edges packs/liminal/capture/current.json --mod mekanism --mod modern_industrialization --mod oritech
python3 $PACKFORGE/analysis --json mod-edges packs/liminal/capture/current.json --mod mekanism --mod modern_industrialization --mod oritech > mod-edges.json
```

## Candidates (CP-461)

`candidates` reads the mod database, the pack's `mods/*.pw.toml` and the grid, and lists mods the database wants that the pack does not have. The database is a Markdown file of tables with `Mod`, `CurseForge` and `P1` to `P3` columns (`packs/verdant/docs/master-mod-database.md`, written for the 1.20.1 packs; `LTM` is cancelled and ignored), plus the `Pending Evaluation` table. A row is a candidate when some pack column is planned (🔄) or optional (📋) and its Verdict does not start with ❌. A mod counts as installed when its name or CurseForge slug matches a pack file stem, a `name` in the pack's `.pw.toml`, or the name and ids in the assignment file.

Each candidate gets a lane from `tools/series/candidate-lanes.json` (regexes on the table's section, its parent section, or the category; first match wins; a section with no rule, such as QoL, has no lane). Candidates for a lane with EMPTY cells (2 points each) or THIN cells (1 each) in the pack's own grid come first, and each lists the cells. The tier is not guessed: the report shows the lane's flagged cells.

`--availability` looks each candidate up in two places. CurseForge: `packwiz -y curseforge add <slug>` runs in a scratch pack that has the pack's `[versions]` and `acceptable-game-versions` from its `pack.toml` (next to the mods folder), one scratch pack per candidate, so it uses packwiz's own CurseForge API access and the same version rules as the pack. It reports `available` (file name and file-id), `no-build` (the project has no file for those versions and loader), `no-project` (no project with that slug), `not checked` (no slug in the database, or packwiz not found; `--packwiz` names the binary) or `error`. Modrinth: a 1.21.1 NeoForge build, by CurseForge slug and then by exact name: `available` (newest version), `no-build`, `no-project` or `error`. A failed lookup is an `error` for that candidate only; the rest of the report still prints. The 31-candidate Liminal run took about 20 seconds.

```
python3 $PACKFORGE/analysis candidates packs/verdant/docs/master-mod-database.md packs/liminal/mods --milestones packs/liminal/milestones/liminal.json --assignment tools/series/mod-assignment.json --availability
```

The Liminal discovery notes (`packs/liminal/docs/series/items/candidates.md`) are prose, not a table, so they are not read; add a lead to the database to have it ranked.

Tests: `make test` in this repository (or `python3 -m unittest discover -s analysis/tests -t analysis/tests`). The shipped-grid tests and the quest-book tests need cp-verdant and skip unless `CP_VERDANT_ROOT` points at a checkout.

## Purpose table (CP-527)

`purpose` reads the snapshot (default `packs/liminal/capture/current.json`) and writes `purpose.csv` and `purpose-summary.md` beside it. `capture/` is never committed. From `packs/liminal`: `make analysis-purpose`. From the repo root: `python3 $PACKFORGE/analysis purpose packs/liminal/capture/current.json`.

One row per item in the snapshot: item id, mod, display name (when the snapshot carries one), tags, recipes that make it, recipes that use it (tag ingredients resolve through the snapshot's tags), loot-table count and the first five table ids, `purpose` and the `rule` that set it, and `purpose_2` and `rule_2`. Counts use the same recipe reading as `mod-edges`; a mod recipe with an output key the reader does not know counts as making nothing.

`purpose_rules.json` holds the rules. They run in order: `tag_rules` (tag id or `*` glob against the item's tags), `id_rules` (regex on the item path, optional `mods`), then `mod_defaults` (per-namespace). The first match is `purpose`; the next match with a different purpose is `purpose_2`. No match gives `unflagged`. A rule with a missing or wrong-type field (`tag` and `mods` must be lists of strings, `id_regex` and `mod` strings) or a regex that does not compile stops the run with an error naming the rule id. Change the rules and run again; never edit the output. The first lines of `purpose-summary.md` show items, rows (they must be equal) and the unflagged count; then items per purpose, items per mod per purpose, and the mods that provide each purpose.

Purposes added in CP-546 (area/thing, no existing one fitted): `building/gadget`, `decor/block`, `decor/bookshelf`, `decor/button`, `decor/chiseled`, `decor/color`, `decor/copper`, `decor/coral`, `decor/pressure_plate`, `decor/sign`, `farming/bees`, `farming/botany_pot`, `farming/leaves`, `farming/sieve`, `farming/trees`, `machine/power`, `machine/smelting`, `magic/alchemy`, `magic/emc`, `mobs/butchery`, `mobs/containment`, `mobs/grinding`, `mobs/simulation`, `power/generation`, `power/transfer`, `storage/container`, `survival/enchanting`, `survival/sleeping`, `survival/temperature_thirst`, `tool/chisel`, `transport/boat`, `transport/rail`, `upgrade/module`, `workstation`, `world/biome_blocks`. Per-mod defaults only cover mods whose items all fit one purpose; an id or tag rule always wins over a default (tests in `tests/test_purpose.py` check the order against this file). The seed numbers came from the 1 Oct recipe dump, not the 11 Dec capture; re-run `make analysis-purpose` and read the unflagged count and the per-mod list in `purpose-summary.md` to pick the next rules.

## Load report (CP-535)

`load-report` reads Minecraft `latest.log` files and answers "which mods cost the most to load". Give `--file` (repeatable; two or more add a stability table) or `--loki-url` with `--session` (the session label, `YYYYMMDDTHHMMSS`, e.g. `20261211T215616`) (it runs a read-only GET `query_range` for `{job="mac", source="prism", pack=..., session=...}`; `--pack` defaults to `liminal`). `--assignment tools/series/mod-assignment.json` renames rows to mod ids so they join with the purpose table (CP-527).

It reports total startup (first line to `Sound engine started`) and the time in each phase (discovery, mod loading, client init), errors and warnings per logger with the top messages (numbers folded), and a ranked table. The log has no true per-mod construction time. `reported ms` is a mod's own "Done in N ms" style line; `span ms` is its first to last line on a `modloading-worker` thread, a proxy. Rows are ranked by the larger of the two. Real per-mod timing needs a profiler (spark startup profiling or a JVM flag in a dev instance, never the shipped pack).

```
python3 $PACKFORGE/analysis load-report --file <instance>/logs/latest.log --assignment tools/series/mod-assignment.json
```
