# modpack-lab

Boots a packwiz modpack on a **headless NeoForge server in Docker** and saves what the server really
loaded: every recipe (after datapacks, KubeJS and load conditions, mod-added types included), the whole item registry, all item, block and fluid tags, and every loot table.
No Prism, no game client. This is a prototype that lives in Liminal now and is meant to move to its own repo.

JEI and EMI show what the server syncs to the client. A server run reads the same source, so recipes that
mods build at startup (for example Ex Deorum's 4 chunks to ore) are included. The jar scraper cannot see them.

## Use

```
make lab-doctor                 # checks Docker, the pack, the output folder, RAM, the port
make lab-snapshot EULA=1        # boots the server, writes capture/current.json (accepts the Minecraft EULA)
make lab-dump EULA=1            # same, then writes docs/recipe_data.json (what series-reach.py reads)
make lab-dump EULA=1 BASELINE=1 # baseline run: the pack's own KubeJS files are left out; replaces capture/baseline.json only
make lab-test                   # unit tests (rotation, meta block, baseline pruning); no Docker needed
```

No Docker: `make capture-install PACK=liminal` from the repository root puts the same exporter into the Prism dev
instance; open a throwaway single-player world, quit, then `make capture-finish PACK=liminal` writes
`capture/current.json` (`meta.capture_method: instance`) and removes the exporter again (CP-643).

Step by step: [docs/runbooks/capture.md](../../docs/runbooks/capture.md).

## Capture folder

Snapshots go to `capture/` (git-ignored, also in `.packwizignore`; never committed). The tool keeps at most three files:

- `baseline.json`: run with the pack's KubeJS off, only replaced by a `BASELINE=1` run
- `current.json`: the latest normal run
- `previous.json`: the run before current

A normal run moves current to previous, drops the old previous, and writes current. Each file is schema 3 ([export/schema.md](export/schema.md)): `items`, `tags`, `recipes`, `sources` (loot tables) and `gaps`, plus a `meta` block (pack, pack version, Minecraft and NeoForge versions, mod count, mod list hash, date,
tool version, run type, whether KubeJS was enabled, how the data was captured).

Options go in `LAB_ARGS`, for example `make lab-snapshot EULA=1 LAB_ARGS="--memory 10G --port 8123"`.
Or call it directly: `$PACKFORGE_ROOT/capture/lab.sh snapshot --pack ../other-pack --out ./out --accept-eula`.

## How it works

1. Serves the pack folder (`pack.toml`, `index.toml`, `mods/`) with a small local web server.
2. Starts `itzg/minecraft-server` (NeoForge, version from `pack.toml`), pointing `PACKWIZ_URL` at it. The image
   installs the mods for the server side only.
3. If the server cannot load a mod (its classes use client-only Minecraft code), the mod is
   left out of the served copy of the pack and the run repeats. The list is kept in `.lab/exclude-mods.txt` between runs. The end of
   the run names the reason per mod: blocked mods fetched from the CDN are loaded (the jars are also copied into the server's `mods/`),
   only the ones the server could not load are missing from the capture. The blocked mods are read from this run's fetch, so a name
   an earlier run left in the exclude file, or one no longer in the pack, is not reported; a `side = "client"` blocked mod's old jar
   is deleted from `.lab/extra-mods/` and the server's `mods/`.
4. A KubeJS script (`export/zz_lab_export.js`) writes recipes, items, tags and loot tables to `kubejs/lab_export/raw.json` in the
   server folder, and also prints them as `[LABDUMP]` lines in the KubeJS log.
5. The server is stopped and `capture.py` adds the `meta` block and rotates the snapshot into `capture/`. It reads
   the `[LABDUMP]` log lines only when the file was not written (then `meta.capture_method` is `log-fallback`;
   otherwise `file`, or `instance` for the no-Docker run).
6. With `BASELINE=1`, step 1 serves the pack without its own `kubejs/` files (the KubeJS mod stays), so the server shows the unedited mod set.

## Files

- `lab.sh`: doctor and snapshot commands (`--direct` runs the server without Docker, inside the server image: the Woodpecker job)
- `../../blocked-mods.txt` (pack root): mods the CurseForge API blocks; `packtool.py fetch-blocked` downloads them from the file CDN (hash checked) before each run, through the shared `../../../../tools/fetch_blocked.py` (CP-477)
- `export/zz_lab_export.js`: the in-game exporter (read-only)
- `export/schema.md`: the snapshot schema and its known gaps
- `packtool.py`: makes the pruned pack copy and detects client-only mods from the crash log
- `capture.py`: adds the meta block and rotates `capture/` (baseline, current, previous)
- `instance.py`: the no-Docker mode: installs the exporter into a Prism instance and finalizes its dump with `capture.py`
- `parse_log.py`: reads the log lines (the fallback when the exporter cannot write its file)
- `tests/`: unit tests, run with `make lab-test`
- `lab.mk`: make targets
- `../../scripts/snapshot-to-dump.py`: Liminal-specific converter to the dump format

## Not verified yet (prototype)

Written without a Docker daemon or the game, so these are unconfirmed until the first real run:

- the KubeJS calls that read the item registry, the block and fluid tags and the loot tables (CP-439; the recipe
  and file-write calls were confirmed in CP-438). `make lab-test` runs the exporter against stand-ins for the KubeJS
  globals only
- whether the image's `PACKWIZ_URL` handling accepts this pack, and the server-side filtering of client-only mods
- whether KubeJS recipe removals and additions are already applied when the exporter runs

CurseForge mods that block downloads cannot be fetched by the installer. The ones listed in the pack's `blocked-mods.txt` are fetched
from the file CDN for you; for any other, put its jar in `.lab/extra-mods/` and run again.

## Not captured

Worldgen features, villager trades and global loot modifiers (listed in `gaps` in every snapshot). The converter still keeps loot from the jar dump.
