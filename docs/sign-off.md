# Waiting on Michael: things to check or decide

A running list of what Pack Forge does now that Michael has not looked at or signed off on yet.
Tick an item when it's checked, or write the decision next to it. New items go at the bottom of their section.
Tickets hold the bigger work; this list is for decisions and checks.

## Look at it and say yes or no

- [ ] **Mods panel layout**: sections Mod pack, Categories, Add-ons, Integrations, Game support, Theme, Mod loader,
      Game version, Power system, Problems. Is that the right order?
- [ ] **Game support** holds API and Library, Bug Fixes, Map and Information, Performance, Server Utility and
      Utility & QoL. Anything to move in or out?
- [ ] **Theme tree**: Adventure / RPG, Cozy, Horror, Magic, Medieval / fantasy, Nature, Questing,
      Tech (Modern tech, Sci-fi, Steampunk / industrial), Vanilla+. Which themes are missing? Should Magic have kinds too?
- [ ] **Game version** allows ticking several versions. Keep it, or allow one at a time?
- [ ] **Default sort** is Name A → Z with a flip button. OK?
- [ ] **Mod page tabs**: Overview, Items, Works with, Settings, Links. Right tabs, right order?
- [ ] **New top bar** (Minecraft, Mods, Items, Mod pack, with the pack's own bar under it). Does the grouping match
      how you work?

- [ ] **Minecraft page**: Ways to play (Vanilla, NeoForge, Forge, Fabric, Quilt) with a "why use it" line each; versions
      grouped by release line with loader badges; click a version for its page, or compare two. Right wording and order?
- [ ] **Loader badges** (key on the page): solid = builds, dashed = test (beta) builds only, half-filled = some releases
      in the line but not all, faded = no builds. Clear enough until real loader icons?
- [ ] **Release-line cards**: each line (26.x, 1.21.x …) shows its loaders rolled up, the most library mods on any
      release in it, your packs on it, and a short "why look" line worked out from that data. Right things to show?
- [ ] **Icons load as you scroll** (speed work): long grids (the Items and Blocks catalogs) fetch icons only near the
      screen, so a fast scroll shows blank squares for a moment. OK, or load them all up front (slower page)?
- [ ] **Icons cached for 10 minutes** (speed work): after `make textures` the browser can show old icons for up to
      10 minutes (a hard reload fixes it at once). Fine, or shorter?

## Check that a rule gives the right answer

- [ ] **Library or content**: a pack mod with fewer than 10 items counts as a library (left out of add-ons, listed
      under "Libraries they need"). JEI, EMI, REI, Jade, The One Probe, KubeJS and CraftTweaker never count as libraries.
      Spot-check the Libraries list.
- [ ] **Building blocks only**: about 70% or more of its items are decoration and nothing else does a job.
      Check Rechiseled, Macaw's and Chipped.
- [ ] **Config setting → item**: a setting changes an item when the item's id appears whole in the setting's name.
      Right for Haven; in Create a few are loose (the render distance for filters points at the Filter item).
- [ ] **What a setting tunes** (Speed, Output, Storage, Power use, Reach, Cost, On/off): read from the mod's own
      description first, then the setting's name. Spot-check a few mods.
- [ ] **Recommended for this pack**: a library mod that is an add-on for, or has content for, a pack mod; its recipes
      use pack items; or it adds a category the pack has little of. It must load here (right Minecraft, loader, needs met).
- [ ] **Conflicts**: two mods tested together count as a conflict if they won't start, or log more than 2 errors
      beyond what each logs alone. Only Create + Dimensional Manipulation shows up. Look at that one.
- [ ] **Upgrade check**: 106 of 339 mods are not on Modrinth, so they don't count either way. Good enough until
      the CurseForge check (PF-30)?

## Check in the game, or run it yourself

- [ ] **Apotheosis Stoneforming** makes cobblestone at layer 1 from sand (JEI shows no catalyst). What does it
      really need?
- [ ] **Haven Cobble Generators** come out at layer ~7, because each recipe takes a water bucket and a lava bucket
      (buckets need iron). Galore is layer 3. Is that where you want them?
- [ ] **Run `make review JAR=… EULA=1`** on a real mod you want to look at (you accept the Minecraft EULA).
- [ ] **Haven license**: the jar says MIT, CurseForge says All Rights Reserved. Which one counts?
- [ ] **Creative Cobble Gen** is in the cobble Compare group. Remove it?

## Open design questions

- [ ] **Recipe editor**: the top bar's old "Items" (your pack's items and their recipes) is now "Recipe editor";
      Minecraft ▾ In the game is the place to browse things. Where should Tags, Mapping, Loot and Generators live
      (still under Recipe editor for now)?
- [ ] **Top bar order and names**: today Minecraft ▾ · Mods · Items ▾ · Modpack. Minecraft ▾ now holds Versions and
      loaders plus "In the game" (mobs, items, blocks, biomes… of plain Minecraft). Items ▾ is still your pack's items
      (vanilla plus mods). Keep these apart, or merge into one "Things" page that shows vanilla and mod things together?
      And which goes first, Mods or Modpack?
- [ ] **Tiles instead of pill walls** on the Minecraft pages: a grid of cards (icon, name, "new in" tag, ★ in your pack),
      grouped (mobs: Mobs / Boats, rafts and minecarts / Thrown, fired and effects / Other; other kinds: by first
      letter with a jump bar). Mobs show their first letter until there are real mob pictures. Easier to scan?
- [ ] **Entity and item twins**: Minecraft keeps the carried item and the placed/thrown entity as two entries with the
      same name (armor stand, boats, trident, snowball…). Their pages link to each other ("As an item" / "In the world")
      and show "How it is made" (recipes in your pack and in plain Minecraft). Mobs are left out, since
      minecraft:chicken the item is raw chicken. Entity tiles say "also an item".
- [ ] **Recipes tab** on Minecraft item and block pages (when your pack has it): How to make it / What it is used in,
      a From filter per mod (Minecraft first), crafting grids 6 a page with arrows. "Used in" stops at 50 (the item
      page's cap). Editing stays in the Recipe editor (button at the bottom).
- [ ] **Every item gets this page**: mod items too (opening on Recipes, since they have no Minecraft history), and
      clicking an item inside these pages stays on them; the Recipe editor is one button away. Each page says where the
      thing comes from: "⛏ Vanilla Minecraft" or the mod's name.
- [ ] **"Used in" counts tools**: an item a recipe names outside its ingredients (a sieve's mesh, a catalyst) now
      counts as used in it, shown "as the mesh". Progression math still uses ingredients only. Diamond Mesh: 199.
- [ ] **JEI-style recipe cards**: machine recipes with the same machine and inputs fold into one card (inputs on top
      with their role, every result below with its chance on the slot and full odds on hover). Diamond Mesh: 199
      recipes, 23 cards, 4 a page. Crafting recipes stay one grid each.
- [ ] **Item page header**: one source badge (Vanilla Minecraft or the mod) and a "★ in <pack>" chip; the big boxes
      and the "Open in the Recipe editor" button are gone (Edit and Retire stay on each recipe). Is the Recipe editor
      still needed, or only as a blank page to design new recipes?
- [ ] **Overview summary**: sentences worked out from the recipes ("Goes in a sieve as the mesh: 99 recipes. It is
      needed there, not turned into the result."). Only mesh, catalyst, tool, mold and die count as "not used up".
- [ ] **Tags on the item page**, c: tags first, with a note when it has none (so it can't join a JEI group as is).
- [ ] **Modpacks tab** on item pages: every known pack whose capture has the item.
- [ ] **Machines it needs**: item pages list the blocks its recipes run in (JEI's catalysts: every sieve for
      sieve recipes), and each grouped recipe card shows "runs in" with the first few; all clickable.
- [ ] **Enchantments**: item pages list what it can take (from the game's enchantable tags; Diamond Mesh: Efficiency,
      Fortune, Silk Touch and three mod ones); each enchantment's page says what it does and every item that takes it.
      Vanilla descriptions are Pack Forge's own one-liners; mod ones need a ".desc" text from the game (new exporter).
- [ ] **JEI info text** ("Meshes are used in sieves…"): the exporter now captures it; shows once you re-capture.
- [ ] **Recipe pager** sits top-right beside the find box and never moves; slot tooltips show at once.
- [ ] **Modpack names are buttons** (item and version Modpacks tabs): yours opens its Modpack page, switching to it
      first if another pack is open; packs only scanned to learn from have no page yet, so they stay plain text.
- [ ] **Modpack page like CurseForge's**: banner, logo, "by <author> · version", links (CurseForge, Modrinth, Website,
      Source code, Discord, whichever the pack's README or site names), the README's tagline and "What this is", and
      its status. Read from the pack's repo (pack.toml, README.md, site/assets), never written.
- [ ] **Copy button** beside every game thing's id; the "★ in <pack>" chip opens the modpack.
- [ ] **Pages float in the middle**: reading pages (item, version, mod, Modpack, upgrade, export) keep their width
      and sit centred, so a wide window trims both margins. Working boards (Mods list, quests, tier board, maps) still
      use the full width. Should the boards be capped and centred too?
- [ ] **Crafting grids always 3×3** (the label still says "fits 2×2"), so cards line up; recipe arrows wrap around.
- [ ] **Spawn eggs**: a mob page shows its egg and the recipes in your pack that make it, with a warning when none do
      (creative only); an egg's page links back to its mob. Groups by "has an egg" for now.
- [ ] **Thing history** shows only releases that have it; a line where every release has it is one bubble ("26.x all 6").

- [ ] **Release pages, "What it added"**: from the game's own data (the server jar's data generator, diffed against the
      release before). Player-facing kinds first (mobs, items, blocks, biomes, structures, enchantments…), the rest folded
      under "Under the hood". Is the split right?
- [ ] **Release pages, "What Mojang says"**: Mojang's launcher patch notes, shown as headings and separate lines.
- [ ] **Java in Docker**: a release that needs a newer Java than this machine has runs the data generator in a
      throwaway `eclipse-temurin` container (only the work folder mounted). 26.x ran that way on Java 25. Should all
      Java work (headless runs too) move into containers, maybe our own image with the tooling built in?
- [ ] **Supported from 1.20**: the versions table hides releases before 1.20 (not scanned, packs that old rarely run).
      Narrow it to 1.21 and 26.x only?
- [ ] **Release rows paged** 10 at a time inside each line, with ‹ › arrows and "1–10 of 12".
- [ ] **Release page layout**: Mojang's summary on top, then ← previous · Compare with [release] · next →, the strip,
      a find box for the whole page, and tabs What Mojang says / What it added / Mods / Modpacks.
- [ ] **Patch-note links**: a capitalised name in Mojang's notes that matches a game thing (things new in that release
      first, then mobs, biomes, structures, enchantments, effects, items, blocks) links to its page. "Spear" stays plain
      because the game only has "Wooden Spear" etc. Too many links, too few?
- [ ] **Note sections** fold: top headings open, the rest closed; "Jump to" opens one and scrolls to it.
- [ ] **"data missing" flag** on a release row when its Mojang notes or game data are not in yet. All of 1.20+ have both;
      1.19.4 is scanned only as the baseline 1.20 compares against.
- [ ] **Thing page, Find out more**: Minecraft Wiki button plus its recipes, advancements and loot tables from the newest
      release that has it (matched by id).
- [ ] **Release page tabs**: What Mojang says (first), What it added, Mods. Mods as a tab here, or jump to the Mods page
      filtered to that release? Try both.
- [ ] **Page per game thing** (mob, item, block, biome…): kind, first seen, still in the newest, a strip of every scanned
      release, and Mojang's note lines that name it. Note lines are matched by name, so some are loose (e.g. a texture
      path). Right first cut?
- [ ] **Colors per kind** (mobs amber, items blue, blocks brown, biomes green, enchantments purple…). Readable?
- [ ] **Your packs vs Mod packs**: a pack is yours unless the registry says `mine = false` (for packs you scan to learn from).

- [ ] **Where tweaks live**: start from the item, save as the pack's own override, and keep defaults in the library?
      Write overrides into the pack repo, or keep them in Pack Forge until export? (PF-29)
- [ ] **Pack wizard**: which questions come first? (PF-31)
- [ ] **Left rail per section** (Minecraft, Mods, Modpack): section name at the top, its pages and sub-pages below, a page's own tabs listed under its name. Width 230px for all three. Does the phase board still have enough room?
- [ ] **Mods page size**: 4 columns by 10 rows (40 mods a page), pager above and below the list, wrapping from the last page to the first. Right size on your screen?
- [ ] **Icon tile colours** in `docs/design/icon-request.md`: which token colour each section, loader and category tile gets. Change any before sending it to Claude Design.
