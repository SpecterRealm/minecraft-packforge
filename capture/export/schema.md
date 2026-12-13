# Capture snapshot schema (version 3)

The exporter (`zz_lab_export.js`) and `capture.py` write one JSON file per run: `capture/baseline.json`, `capture/current.json` or `capture/previous.json`. Snapshots are never committed.

Version history: 1 recipes and tags (log lines); 2 adds `meta` and the direct file write (CP-438); **3 adds `items`, all tags, `sources`, `gaps` and groups `tags` by registry (CP-439)**. `meta.tool_version` is `0.3.0`.

## Top-level keys

| Key | Shape | What it holds |
| --- | --- | --- |
| `schema` | number | `3` |
| `source` | string | `server` |
| `meta` | object | Pack version, Minecraft and NeoForge versions, `mod_count`, `mod_list_hash`, `date`, `run` (`current` or `baseline`), `kubejs` (`enabled` or `disabled`), `capture_method`, `loot_method`, `tool`, `tool_version` |
| `items` | `{item id: {mod, stack, tags}}` | The whole item registry, not only recipe outputs. `mod` is the id's namespace. `stack` is the max stack size. `tags` are the item tags that list the item (worked out from `tags.item`) |
| `tags` | `{item, block, fluid}`, each `{tag id: [member ids]}` | Every tag of each registry as the server resolved it (datapacks and KubeJS included). Members are ids, sorted |
| `recipes` | `{recipe id: raw recipe JSON}` | Every recipe in the server's recipe manager, as the game's own JSON. The `type` field says the machine or category; mod-added types are kept raw, so inputs, outputs and counts are whatever that mod's JSON holds |
| `sources` | `{block, entity, chest, fishing, archaeology, other}`, each `{loot table id: table JSON}` | Every loot table, sorted by its id: `blocks/` is `block`, `entities/` `entity`, `chests/` `chest`, `gameplay/fishing*` `fishing`, `archaeology/` `archaeology`, anything else `other` |
| `gaps` | list of strings | What this schema does not capture (below) |
| `done` | object | Counts (`recipes`, `tags`, `block_tags`, `fluid_tags`, `items`, `loot_tables`, `errors`), `methods` (which way each section was read) and `error_samples` (the first 20 errors) |

## How each section is read, and when it is thinner

- `meta.capture_method` is `file` when the exporter wrote its file, which is the normal case. It is `log-fallback` when only the `[LABDUMP]` log lines could be read: then `recipes` and the item tags the recipes use are present, and `items`, block and fluid `tags` and `sources` are empty.
- `meta.loot_method` is `server` (read from the running server with the game's codec), `jar-scan` (the exporter could not, so `capture.py` read `data/*/loot_table/**.json` from the server jar, the mod jars, `kubejs/data` and datapacks; it cannot see tables a KubeJS script changes at run time) or `none`.
- `done.methods` names the way each section was read (`items`, `item_tags`, `block_tags`, `fluid_tags`, `loot`). `item_tags: recipe-ingredients` means the registry read failed and only the tags that recipes use were captured, as in schema 2. A section whose method is `none` is empty.
- A baseline run (`meta.kubejs: disabled`) has the same sections with the pack's `kubejs/server_scripts/` removed.

## Known gaps (not captured, not built in CP-439)

- Worldgen features (ore veins, structures, biome modifiers).
- Villager trades.
- Global loot modifiers (they change drops without editing a loot table, so `sources` can differ from what players get).

## Reading it

```
jq 'keys' capture/current.json
jq '[.items | length, ([.recipes[] | .result.id? // .result.item? // empty] | unique | length)]' capture/current.json
jq '.sources | map_values(length)' capture/current.json
jq '.tags | map_values(length)' capture/current.json
jq '.done.methods, .done.error_samples' capture/current.json
```

`scripts/snapshot-to-dump.py` reads `recipes` and `tags.item` only; it does not use `items` or `sources` yet.
