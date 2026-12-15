# Minecraft data

What Pack Forge knows about Minecraft itself, apart from any pack. Code: `mcmeta/`. Data: `workspace/library/minecraft/` (git-ignored).

| What | Command | Source | Kept in |
|---|---|---|---|
| Releases and loader support | `make mc-fetch` | Mojang version manifest, loader metadata APIs | `releases.json` |
| Patch notes | `make mc-notes` | `launchercontent.mojang.com/v2/javaPatchNotes.json` | `notes/<mc>.json` |
| What each release has (items, blocks, mobs, biomes, enchantments…) | `make mc-registries SINCE=1.20` | each release's server jar, run through Mojang's data generator | `registries/<mc>.json` |

## Registries

`make mc-registries` downloads one server jar at a time, checks its SHA-1, runs
`java -DbundlerMainClass=net.minecraft.data.Main -jar server.jar --reports --server`, keeps the registry lists and
deletes the jar. The data generator starts no server and writes no `eula.txt`; the export fails if one appears.

Java: 1.20.5 and later need Java 21, 26.x needs Java 25. When the local Java is too old it runs in Docker
(`eclipse-temurin:<N>-jre`), so no extra Java is installed on the machine. `SINCE` also scans the release before it as
a baseline, so the first supported release has a "what it added".

Pack Forge supports lines from 1.20 (`mcmeta.SUPPORTED_FROM`); older releases are listed but not scanned.

## Where it shows

- Versions table and release pages (`#mc`, `#mc/v/<mc>`): notes with links to the things they name, what each release added, compare two releases.
- Catalogs (`#mc/all/<kind>`) and a page per thing (`#mc/t/<kind>/<id>`): which releases have it, related recipes and advancements, spawn egg, the item/entity twin, and for pack items the pack's recipes.
- Pack items not in vanilla get the same page, filled from the pack's capture (JEI info, machines, enchantments, tags, recipes, modpacks).

Enchantment descriptions come from the capture (mods ship `enchantment.<ns>.<id>.desc`); vanilla ones without a
captured text fall back to `mcmeta.ENCHANT_DESC`.
