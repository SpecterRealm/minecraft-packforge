# Pack Forge

Local web GUI for building Minecraft modpacks: browse every item, recipe, mod and quest in a pack, see what each Minecraft release added, check progression and health, and export changes. Deterministic, from captured game data; no AI at edit time. Open checks and design decisions live as acceptance criteria on the Pack Forge (PF) tickets in Iris.

## Running

```
make serve          # http://localhost:7420
```

Packs and game instances are listed in `packforge.toml` (copy `packforge.toml.example`; git-ignored). With no file, packs are discovered in a [minecraft-modpack-cp-verdant](https://github.com/MichaelHeaton/minecraft-modpack-cp-verdant) checkout (`CP_VERDANT_ROOT`, default `~/Projects/specterrealm/minecraft-modpack-cp-verdant`) and Prism instances named `CP-<Pack>-Dev` are matched to them. The top bar switches between packs that have a capture.

```
make instances                # packs, instances, and what each has in the workspace
make import PACK=liminal      # copy the pack repo's capture into the workspace
make names PACK=liminal       # real item names from the instance's mod jars
make textures PACK=liminal    # item icons, resolved through the mods' models
python3 -m registry capture-hint --pack liminal   # capture commands with the instance path filled in
python3 server.py --pack liminal --config packforge.toml
```

## Pages

- **Minecraft ▾**: release lines from 1.20 on (loaders, mods, modpacks), a page per release (Mojang's notes with links, what it added, compare two releases), and catalogs of everything in the game (mobs, items, blocks, biomes, enchantments…). See [docs/minecraft-data.md](docs/minecraft-data.md).
- **Item pages** (`#mc/t/item/<id>`, any pack item opens one): JEI's info text, a usage summary, machines it needs, enchantments it takes, tags, JEI-style recipe cards (one per machine and input, every drop with its chance), and the modpacks that have it. Enchantment pages say what each does and what takes it.
- **Mods**: a card per mod, overlap, what the pack loses without it. **Recipe editor**: a recipe builder (crafting table, furnaces, campfire, Ex Deorum sieves) with an item panel to drag from; saved recipes export as a KubeJS script. Tags, Mapping and Loot sit in its rail.
- **Modpack**: the pack's banner, author, links and blurb (read from its repo), then progression, quests, health, upgrade check and export.

## The game mod

`mod/` is a NeoForge 1.21.1 mod that stays in a pack's dev instance and records what the running game knows (recipes, JEI categories, machines and info pages, items, tags, loot, enchantments, configs, key bindings…). Runbook: [docs/jei-dump.md](docs/jei-dump.md), [docs/headless.md](docs/headless.md).

```
make mod-build && make mod-install PACK=liminal   # then join a world; "Capture done" in chat
make mod-collect PACK=liminal                     # copy the capture into workspace/liminal/capture/mod/
```

Restart `make serve` after a collect.

### Creator tools

With the jar in a dev instance (`make mod-install PACK=verdant AUTO=` installs it without captures):

- A new world of type **Pack Forge Workshop** starts in a walled, lit room, in a biome where nothing spawns.
- `/testroom` builds that room around you in any world.
- `/testkit <chapter>` places Creator Kit Crates with the raw materials and machines for what the chapter's item tasks ask for. `/testkit <chapter> items` gives the asked items instead. Chapters are named by their quest file, and reading them needs FTB Library.
- `/testkit <name>` also places a hand-written kit from `config/packforge/kits/<name>.json`: `{"items": [["minecraft:piston", 16]]}`.

- The **Creator Kit Crate** (purple, with a C) is the mod's own store of 540 stacks, nine rows of thirteen at a time: scroll for the rest. Hoppers and pipes reach everything. It is in the Pack Forge Workshop creative tab.
- On the crate's screen, pick a quest (or a hand-written kit) and **Fill**, which empties the crate first and needs cheats:
  - **Finish quest**: the items the quest asks for.
  - **Craft quest**: raw materials (ingots, gems, ores, logs, stone) and the machines to make those items.
  - **Catch up**: what the quests before it asked for, plus those raw materials.
- The crate's crafting grid takes items from it; JEI's + button on a crafting recipe lays the recipe out.
- The search box at the top filters the crate and types into JEI (`@mod` for one mod).
- With FTB Quests, the quest list shows what is open, done or locked, and can show only one chapter, or fill a whole chapter at once. **Next open** moves to the next quest you can do, **In book** shows it in the quest book.
- **Session log:** with cheats on, each fill and each quest completed is written to `packforge/sessions/<start time>.jsonl` in the game folder.
- **Groups page:** search items, or show only those not in a group yet; click items or drag across them (or **Add all shown**), name the group, **Save**. Clicking an item that is in the group picks it (red) for **Remove** or **Split off**, which moves the picked ones into a new group; **Pick shown** picks every shown one. The drop-down lists every group. Any of them can be changed: saving the pack's or a built-in group makes your own version and switches the original off, and **Revert** brings it back. A group saved this way lists its items one by one, so an item added by a later mod does not join it by itself. **Completed** ticks a group off, kept in `config/packforge/groups-done.json`. An item can be in several groups. JEI shows it in one: the group it was added to last, or the one you press **Show here** in. It is faded in the others, which keep it.

### Our files first, adapters for other mods

The creator tools keep their own data in `config/packforge/`; that is the source. Another mod gets it through an adapter (`creator/adapter/`), which writes it the way the mod wants and reads back what the mod already has. Changing or replacing a mod then means writing an adapter, not building the groups again. The screens are ours: other mods' data, not their UIs.

Groups: `GroupAdapter`, with one adapter so far, for Collapsible Groups (JEI). It writes `config/collapsiblegroups/groups/custom_<name>.json`, ranked above other groups, with only the items that group shows; which group shows an item is in `config/packforge/groups-shown.json`. A replaced group is switched off with `"enabled": false` in its own file, or in `enabled_overrides.json` if it has no file there.

The commands need cheats and work in any game mode, so you can play a test in survival. `cd mod && ./gradlew runGameTestServer` runs the mod's tests.

### The workshop instance

To try the tools without loading a whole pack, quit the game and run `make workshop`. It builds the mod, makes or updates the Prism instance **Pack Forge Workshop** with the mod groups turned on in `workshop/mods.toml`, and starts it. An instance with no quests gets the starter chapter in `workshop/quests`. The jars are copied from the `CP-Verdant-Dev` instance. The game opens on the workshop's own start screen; **Enter the workshop** opens its world, made the first time with the Pack Forge Workshop world type and cheats on. With cheats on, the inventory key (**E**) opens the tool in place of the inventory: your armor, off hand and items, your own storage saved with the world, quest filling, crafting and groups. **Vanilla** in the left menu opens the normal inventory, with the creative item tabs and whatever other mods add to it. A **Back to Pack Forge** button there returns. The **Gear** page (or a click on an empty armor or off hand slot) lists what fits each place from the game's own registry, puts it on, and compares its stats with what is there. The items come a page at a time, with the item's enchantments under them, and those the game does not allow together are greyed out. Beside them are the item's stats and your totals in everything worn and held. Pointing at a modifier says what it does, and those on the item are listed under the stats. The words are `enchantment.<mod>.<name>.desc` and `.short` language keys: Pack Forge has them for the game's own, and a mod's `.desc` is used when it ships one. Clicking what is already there takes it off. For a tool it says what it digs, which tier of block drops for it and what else it does, as the game answers, so a mod's tools are read the same way. Clicking that lists every block that needs a tier, and which drop for the tool. Six beacon effects can be switched on to see the totals under them; the player does not get them. Totals are green or red against a bare player. The screen follows the GUI Scale setting, and only goes below it where it would not fit the window. **Take all shown** moves what is listed, or what the search finds, into your inventory. The Creator Kit Crate block still works for a store that stands in the world.

### Recipes that scripts change, and recycling

The Items page marks a recipe that no data pack file has as added by a script, and still lists one that a script took
out of the game, marked as removed. That is how KubeJS changes show. It also reads recipes that give several things
by chance: Create's machines and Create Reclamation's Reclaimer, each with the average before the machine's own loss.

The workshop's `scripts` and `recycling` groups in `workshop/mods.toml` bring in KubeJS, Create, the Reclaimer and the
recycling script and table from the source instance.

### Testing screens without the mouse

Make the folder `config/packforge/drive/` in a game instance and the mod reads `in.txt` there, one command a line, to
open screens, click, type and take screenshots, so the screens can be checked while you work in another window. The
commands are listed in `mod/src/main/java/dev/packforge/creator/client/Drive.java`.

### The Quests page

Search and click an item to plan a quest for it. Planned quests and those already in the quest book are listed by chapter; a planned one can be given a chapter and told which quests come before it. Each is marked where its item cannot be got from the **Start** list, with the steps back to what is missing. The check counts recipes whose machine can also be got, what broken blocks drop, trees from saplings, stripping and composting, and leaves out items flagged for removal. It does not count mob drops, chests, trades or fluids, so put those in the start. The plan is the pack's own `config/packforge/quests.json`; nothing is written to the quest mod yet.

### The Items page

The left column chooses every item or one kind of recipe the game has loaded, which lists its machines, marked blue, and what it makes. A second click on a kind turns it off. The game's own kinds come with their machines. For a mod's kind that shows none or the wrong one, **Set machines** lets you click any item to add or remove it, kept in `config/packforge/machines.json`. A kind with no machine yet shows an orange `?`. Ex Deorum's sieves are read from the recipe data, with each drop's chance. Brewing, composting, the anvil and other work done in code have no recipes to list.

Every page of the crate's screen is the same size and keeps the same space inside its edges, so changing pages moves nothing. On the Gear page an empty place shows a faint outline of what goes there. The list is also filtered by **To remove**, the flagged items, and by a drop-down of mods where one or several can be ticked. The search keeps its text from page to page. The X beside it empties it. Searches take `@` and part of a mod's id or name, alone or beside other words, as in JEI. The chosen one shows its recipes laid out one at a time, in three lists: **Made**, the recipes that make it; **Used**, those it goes into; and **Makes**, those it makes as a machine. As in JEI, a left click on any item shows how it is made and a right click what it is used in; the arrows beside the search go back and forward through the items looked at. A sieve opens a loot table over the list instead of single recipes: everything one block can give down the side, the meshes across, and what each mesh gives of each drop. Green marks a drop's best mesh, a blue outline the column of the mesh that is best for most drops. Drops are listed by name; click a mesh to sort by it, scroll with the wheel or the bar at the side, and close the table with `X`. `Clear` at the end of the search bar empties it. Hammers, crooks, barrels and crucibles open a table of the same kind: what goes in (with the fluid or block it needs beside it), what comes out, and how much or how likely. A fluid stands as its bucket under the fluid's name. Silent Gear's salvager lists what each item gives back; its own gear gives back the parts it was made of. The brewing stand lists each bottle, what to add and what you get, read from the game's brewing rules, one row for all the ingredients that do the same (click them to see each). Clicking a potion searches JEI for it. The grindstone, loom, cartography table, axe stripping and scraping, waxing, villager trades, loot and Silent Gear's tool actions are listed too, read from the game's code and data. Trades are gathered by asking each one many times and leave out treasure maps; loot does not work out chances, and needs a world of your own. The list of kinds is alphabetical, and one with a change to look at is outlined in orange. The enchanting table has a what-if view: choose an item and the blocks around the table, and read each offer's levels and the odds of each enchantment, from the game's table or from Apothic Enchanting where it is installed. The composter and furnace fuel list what they take, in rows by chance and by how much it smelts. The anvil shows what mends what, and what it does with any item; flagging an item for removal does not change brewing. A use is marked where the recipe would break without the item.

**Flag for removal** records the item, and a substitute if you choose one, in `config/packforge/items/removed.json`. **Apply to game** then drops the recipes that make a flagged item, puts the substitute into those that need it, and drops the ones with none; **Undo** puts them back. The same changes are written as data pack files under `config/packforge/export/recipes`, which a pack can ship without Pack Forge. Loot, trades, brewing and recipes a mod works out in code are not touched or counted.

### Taking items and emptying your inventory

The button over the Inventory page's grid switches between your storage and every item of the game; in creative it starts on every item. Taking works as in the creative menu: right-click takes one and then puts one back, left-click takes one and then one more, shift-click takes a stack, and a number key puts a stack on that place of the hotbar. **Empty Bar**, **Bag** and **All** destroy what is on the hotbar, above it, or everything you have, worn items included, without asking.

## Design guidance for the screen

- **Show what changed.** Something new or reworked on the screen is listed in `creator/client/Changes.java`: its page gets an orange dot in the menu and the area a dashed orange box, until the developer ticks the box. An area that changes again gets a new id. Signed-off areas look ordinary. Which changes are signed off is each developer's own (`config/packforge/signed-off.json`), never part of a pack.
- **One step at a time,** so that each can be tried and signed off.
- The pages look alike: search across the top, menu on the left, and the page in view is light with a purple edge.

## Adding a mod to the workshop

The Pack Forge screen stands in for the inventory, so each mod added to `workshop/mods.toml` is checked for what it changes there, and what it needs is added to the screen:

1. Note the mods it depends on, which come with it, and any mod that builds on it.
2. With the group on, open **Vanilla** and compare with the screen without it: new slots, buttons, tabs, panels, in survival and in creative.
3. For each change, add support to the Pack Forge screen behind an adapter that is active only with that mod loaded, or record it on the mod's ticket as reached through **Vanilla**.
4. Check the other pages that read the game's own data: Gear (new slots and stats), Groups and quests.

## Where things live

Pack Forge never writes into a pack's repo on its own. Everything it produces or you edit goes in `workspace/<pack>/` inside this repo (git-ignored; set `[workspace] root` in `packforge.toml` to move it):

```
workspace/liminal/
  capture/        current.json (imported), names.json, textures/, icons-missing.json
  edits/recipe-edits.json     your recipe changes (edited, custom, retired)
  edits/tag-edits.json        items you added to or took out of item tags (new tags too)
  milestones.json             tier board edits
  export/                     the package: manifest.json, recipes.json, kubejs/server_scripts/packforge_recipes.js
                              (and packforge_tags.js when tags were edited)
  cache/impact.json           the headless runs' summary, rebuilt when a run changes (safe to delete)
```

Getting changes out is two separate, deliberate steps, both on the **Export** tab (or `python3 -m registry export|deploy|repo-import`):

1. **Test in the game:** `deploy` copies the scripts into the pack's Prism instance. The Export tab shows the instance and the repo as out of date as soon as a recipe or tag changes after a deploy or import. `deploy --remove` takes it out again (do this before running a capture).
2. **Update the pack repo:** `repo-import` writes the script where that repo's layout wants it, using the pack's `importer` (`cp-verdant` is built in and puts both scripts in `kubejs/server_scripts/tweaks/`; add others in `packexport/__init__.py`). It is a dry run unless you pass `--yes`, and you review and commit in the pack repo yourself.

## Files

- `server.py` — Python stdlib HTTP server + JSON API. Threaded: files are served in parallel, API calls take turns. On start it builds the pack's indexes in the background ("Warm: … ready" in the log) so the first page opens without waiting.
- `static/index.html` — single-page SPA front end
- `brand/` — brand package (colours, fonts, tokens); see `brand/BRAND-NOTE.md`
- `registry/` — packforge.toml loader, workspace layout, instance discovery, item names and icons from the mod jars
- `edits/` — recipe edits (edited, custom, retired), stored apart from the capture
- `packexport/` — export package, deploy to an instance, repo import adapters
- `analysis/` — the analysis engine (item graph, tiers, layers, lanes, purpose, load report); see `analysis/README.md`
- `capture/` — the capture tool (headless server or in-instance exporter → schema 3 snapshot); runbook `docs/capture.md`
- `snapshot_diff/` — diff two schema 3 snapshots; runbook `docs/snapshot-diff.md`
- `mcmeta/` — Minecraft releases, loaders, Mojang's patch notes and each release's registries; `docs/minecraft-data.md`
- `mod/` — the Pack Forge game mod (Java, Gradle); `headless/` — dedicated-server captures, one mod at a time
- `library/` — the mod library shared across packs (`workspace/library/`)
- `modlist/` — the mods our packs run, with a name and labelled links each (`modlist/mods.jsonl`). Everything else we know is private, in `workspace/modlist/`. `python3 -m modlist with create ae2` lists the mods that work with both, `paste` adds the mods linked in a page you copied, `github <mod>` finds projects that name a mod, `gaps` lists mods with no link besides CurseForge. Do not save CurseForge API data here, its terms forbid it
- `layering/`, `compare/`, `overlap/`, `modcards/`, `packissues/`, `categories/` — the views' analysis
- `loot/`, `configs/`, `keybindings/`, `generators/`, `quests/`, `questlayout/`, `tierboard/` — readers for each capture file
- `tests/` — the web server's own tests; every package has its own `tests/`

The tool code lives here; the pack data it reads (milestones, mod assignment, quests, snapshots) stays in cp-verdant (PF-4).

## Status

Prototype (scope 1 of 5). Layer numbers are a rough BFS approximation; CP-642 is the real layer engine. Item names come from `capture/names.json` (`make names`); items without a lang entry fall back to a name derived from the ID.

## CI

`make check` runs the lint gate (Python compiles, shell parses, the page's JS parses, Woodpecker escaping) and every package's unit tests. `make lint-setup`, once per clone, runs the lint gate before every push. Nothing checks the pages in a browser or the design rules yet (PF-37).

CI runs the same on every pull request (`.woodpecker/checks.yaml`). Releases: tag `v<semver>` on `main`. See [docs/ci.md](docs/ci.md).
