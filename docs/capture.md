# Capture a pack snapshot (modpack-lab)

The capture tool lives in Pack Forge `capture/` (moved from cp-verdant `packs/liminal/tools/modpack-lab/`, CP-651, PF-4). The pack, its snapshots and the make targets stay in cp-verdant: every command below runs in a cp-verdant checkout, and `packs/liminal/Makefile` includes `$(PACKFORGE_ROOT)/capture/lab.mk` (`PACKFORGE_ROOT` defaults to `minecraft-packforge` beside the cp-verdant checkout).

## Summary

- Status: written and unit tested (CP-438 laptop run, CP-455 Woodpecker job). Neither has run on a real server yet; the Woodpecker job waits on its first hand-started run on the CurseForge agent (CP-496).
- Last verified: the recipe and file-write path ran on Mike's laptop (CP-438). The wider capture (items, all tags, loot tables, CP-439) has only run against stand-ins for KubeJS. `make lab-test` passes (rotation, meta block, baseline pruning, git-ignore, direct mode against a fake server, the release store against a fake GitHub).
- What it does: boots the Liminal pack on a headless NeoForge server in Docker, has a KubeJS server script write every recipe, the whole item registry, all item, block and fluid tags and every loot table to a file, and keeps at most three snapshots in `packs/liminal/capture/`.
- Needs: Docker running, Python 3.10 or later, about 8 GB free RAM, and the pack's `index.toml` refreshed. Or no laptop at all: the [Woodpecker job](#run-it-on-woodpecker-no-laptop-cp-455).
- No Docker: [run it in your own dev instance](#run-it-in-your-own-instance-no-docker-cp-643). Same exporter, same schema 3 file, offline once the instance is installed.

## When to use this

- You want to see what recipes the server really ends up with (after datapacks, KubeJS and load conditions).
- You changed mods or KubeJS and want a new snapshot to compare with the last one.
- You added or cut mods and need a new baseline.

## Run it in your own instance (no Docker) (CP-643)

The default way. The same exporter runs inside the Prism dev instance `CP-Liminal-Dev`: you open a throwaway single-player world, its built-in server runs the exporter, and the same finalize step writes `capture/current.json`. No Docker, no network once the instance has the pack installed. It needs Python 3.10 or later and an installed dev instance (`make liminal-launch` or `make PACK=liminal dev` once).

From the cp-verdant root:

1. Put the exporter into the instance. It finds the instance from the pack's `PRISM_INSTANCE` (`CP-Liminal-Dev`); another folder goes in `LAB_INSTANCE=<instance>/minecraft`. It also deletes a dump an earlier run left there.

   ```
   make capture-install PACK=liminal
   ```

   It prints the next steps and the exporter's path, `<instance>/minecraft/kubejs/server_scripts/zz_lab_export.js`.

2. Start `CP-Liminal-Dev` in Prism and create a new single-player world (any type; it is thrown away). The exporter runs while the world loads. Wait until you are in the world; `<instance>/minecraft/logs/kubejs/server.log` then ends with `[LABDUMP] done`.

3. Save and Quit to Title, or quit the game.

4. Write the snapshot and take the exporter out of the instance:

   ```
   make capture-finish PACK=liminal
   ```

   It reads `<instance>/minecraft/kubejs/lab_export/raw.json` (or the `[LABDUMP]` log lines if the file was not written), writes `packs/liminal/capture/current.json` with the same rotation as the Docker run, sets `meta.capture_method` to `instance`, and removes the exporter. If there is no finished dump it writes nothing, leaves the exporter in place and says so: open a world again and rerun step 4. Without a pending `capture-install` it refuses, so the same dump is never finalized twice, and it ignores log files older than the install.

What differs from the Docker run:

- `meta.capture_method` is `instance` instead of `file` (still `log-fallback` when only the log lines could be read). The snapshot keys and their shapes are schema 3, unchanged.
- The game's own server loads the client-side mods too, so a mod the Docker server has to leave out is in this snapshot.
- No baseline run: a baseline needs the pack's KubeJS scripts off, so `baseline.json` still comes from `make lab-dump EULA=1 BASELINE=1` (Docker) or Woodpecker.
- No loot-table fallback: if the exporter cannot read loot tables, `sources` is empty and `meta.loot_method` is `none` (the Docker run reads them from the server's jars instead).
- `docs/recipe_data.json` is not rewritten; run `python3 scripts/snapshot-to-dump.py --snapshot capture/current.json` from `packs/liminal` if you need it.

Not run in game yet: the targets are unit tested against a stand-in instance folder and a fixture dump (Pack Forge `capture/tests/test_instance.py`), not a real world load.

## Run it in Docker

From `packs/liminal`:

1. Check the setup. Fix every `FAIL` line before going on.

   ```
   make lab-doctor
   ```

2. Normal run. The first run downloads the Docker image and the mods, so it can take 10 to 20 minutes.

   ```
   make lab-dump EULA=1
   ```

   `EULA=1` accepts the Minecraft EULA (https://aka.ms/MinecraftEULA). This writes `capture/current.json` and then `docs/recipe_data.json`.

3. Baseline run (only after the first normal run, and again whenever mods are added or cut). This leaves the pack's own `kubejs/` files out, so it shows the unedited mod set. It replaces `capture/baseline.json` and nothing else.

   ```
   make lab-dump EULA=1 BASELINE=1
   ```

Options go in `LAB_ARGS`, for example `make lab-dump EULA=1 LAB_ARGS='--memory 10G --port 8123'`.

## Run it on Woodpecker (no laptop) (CP-455)

The job `.woodpecker/liminal-capture.yaml` runs the same capture on the homelab k3s cluster, on the CurseForge agent (CP-496), so an agent or Mike can start it without a laptop. There is no Docker there: the step image is `itzg/minecraft-server:java21` itself, and `lab.sh snapshot --direct` starts the server from the image's own `/start` inside the pod. One step, `capture` (boots the server, 10 Gi pod, up to 20 minutes per round); at the end it prints the item, tag, recipe and loot-table counts of the snapshot it wrote, so a run shows it worked. The snapshot is not stored anywhere yet: it is held in the step pod and lost when the run ends, until Iris Files takes it (CP-456). For a snapshot you can keep, use the laptop run above.

### Which agent it runs on (CP-496)

The pipeline sets `labels: {network: curseforge}`, so it runs on the CurseForge agent, not the default one. The mods are fetched through the CurseForge API, which only that agent's steps can reach. What that means for a run:

- Only a **manual run on `main`** (or a tag or release event) of this repository starts a step pod there. A run on any other branch, or from a pull request, is refused by the admission policy.
- The agent refuses step pod labels, so the pipeline number reaches Loki as the pod annotation `ci.specterrealm.com/pipeline` (same `woodpecker_pipeline` label, so `woodpecker_step_log` works as before).
- Egress is DNS plus internet HTTPS (80 and 443) only. The step needs no more: `capture` starts the server on `127.0.0.1` and downloads the NeoForge installer, Minecraft files and mod jars over HTTPS. Most mods are `metadata:curseforge` entries with no `url`, so packwiz-installer looks them up through `api.curseforge.com` first, then downloads from the CurseForge CDN (`edge.forgecdn.net`, `mediafilez.forgecdn.net`), Modrinth (`cdn.modrinth.com`) and Maven hosts.
- The namespace allows 10 Gi per container and 12 Gi requested in all, so the 10 Gi capture step fits and a second run is refused at once. The agent runs one workflow at a time. `k3s-gpu01` is still the only node with room, so every step keeps the node pin.

### Start it

1. Open Woodpecker (`https://woodpecker.specterrealm.com`, LAN or VPN), the repository `minecraft-modpack-cp-verdant`, then **Manually run pipeline** on branch `main`.
2. Add the variables `JOB` = `liminal-capture` and `EULA` = `true`. `EULA=true` accepts the Minecraft EULA (https://aka.ms/MinecraftEULA). For a baseline run also add `BASELINE` = `1`. Without both required variables nothing starts.
3. Run one at a time. The capture pod asks for 10 Gi and the step namespace allows 12 Gi in all, so a second run fails at once with a quota error; wait for the first one to end. The pod can only fit on `k3s-gpu01`, and every step is pinned there.
4. Read a failing run with `woodpecker_step_log(repo, pipeline, step)`. The capture step logs a line every minute, the memory the pod used (`peak memory: N MiB`) and the pod's limit.

### Where the snapshot lands

Nowhere yet. It is written to `packs/liminal/capture/` inside the step pod, which is deleted when the run ends. Read the counts the step prints at the end (`woodpecker_step_log(repo, pipeline, "capture")`). Until Iris Files stores it (CP-456), a snapshot you want to keep comes from the laptop run (`make lab-dump`), which writes it under `capture/` in your checkout (never committed).

### What it needs once (hand steps for Mike, LAB tickets)

- The repository turned on in Woodpecker ([enable a repository](https://github.com/MichaelHeaton/homelab-infra/blob/main/docs/runbooks/woodpecker-enable-repo.md)).
- The CurseForge agent running, with the step LimitRange maximum at 10 Gi (homelab-infra, LAB-2518 and LAB-2574; both merged).

### Not verified yet

The job has not run. Unconfirmed until the first run: the `kubernetes` `nodeSelector` syntax on the running Woodpecker version, that the image has (or can install) `python3`, that the image's `/start` stops cleanly on TERM, and the pod's peak memory.

## What you should see

- The last lines of a good run: `dump finished; stopping the server`, then `N recipes, M tags -> capture/current.json (capture method: file)`.
- The snapshot has every section. Check with `jq 'keys' capture/current.json` (expect `done gaps items meta recipes schema source sources tags`) and `jq '.done.methods, .done.error_samples' capture/current.json` (every method should name a real way, none `none`). The schema is in `tools/modpack-lab/export/schema.md`.
- `capture/` holds only `baseline.json`, `current.json` and `previous.json`. After a second normal run, the old current is now `previous.json`.
- Each file starts with `"meta"` listing the pack version, the mod list hash, the date, the tool version, `"run"` (`current` or `baseline`) and `"kubejs"` (`enabled`, or `disabled` in the baseline).
- If the run says `WARN: the exporter did not write its file`, the file write does not work on this KubeJS version. The snapshot was read from the log lines instead (`"capture_method": "log-fallback"`). Report that on the ticket.

## The three files

| File            | Written by                 | Replaced when                                                           |
| --------------- | -------------------------- | ----------------------------------------------------------------------- |
| `baseline.json` | `make lab-dump BASELINE=1` | only on another baseline run                                            |
| `current.json`  | a normal run               | every normal run                                                        |
| `previous.json` | the rotation               | every normal run (it gets the old current; the old previous is dropped) |

A run that did not finish never changes the folder. Snapshots are never committed: `capture/` is in `.gitignore` and `.packwizignore`.

## If it fails

- `docker is installed but not running`: start Docker Desktop, then run `make lab-doctor` again.
- A mod cannot be downloaded (CurseForge blocks some, CP-399): the tool fetches the mods listed in `blocked-mods.txt` (pack root) from the CurseForge file CDN and checks each jar against the hash in its `pw.toml`; the run prints one `blocked mod ...: ok` or the reason it failed. The fetch is the shared `tools/fetch_blocked.py` (CP-477), the same one `make dev-fetch-blocked` uses for the Prism instance. If a run stops with `excluded from the CurseForge API`, add the mod it names to that file; `make check-blocked` lists every mod that needs a line. A mod that cannot be fetched that way: put its jar in `.lab/extra-mods/` and run again. The fetched jars are copied into the server's own `mods/` folder as well as `/mods`, so they load in every run (CP-508). They are kept out of the _served_ pack only so the installer does not try the blocked download; the end of the run lists them as "fetched from the CDN and loaded on the server", never as left out.
- A mod the server cannot load (its classes touch Minecraft client code on a dedicated server: `invalid dist` / `DEDICATED_SERVER` in the log) stops the server: the tool leaves it out of the served copy and repeats (up to 10 rounds). The list is in `.lab/exclude-mods.txt`, which also holds the fetched blocked mods; the end-of-run report separates the two, and only the first kind is missing from the snapshot. That is not the same as client-only. Set `side = "client"` in a `pw.toml` only after reading the jar's `neoforge.mods.toml` and classes: no items, blocks or recipes of its own, and dependencies or mixins that mark it client side. A content mod that fails to load on a server (Mek-create-Turbine was one: its network class calls `net.minecraft.client.Minecraft`, so it was removed from the pack) is a bug to fix upstream or a reason to drop the mod, not a `side` change. A blocked mod that is already `side = "client"` is not fetched for the server at all, and a jar of it an earlier run fetched is deleted from `.lab/extra-mods/` and the server's `mods/`; the report lists it as client side. `.lab/exclude-mods.txt` is kept between runs, so the report takes the blocked mods from this run's fetch and skips names no longer in the pack: an old entry is never reported as loaded or left out.
- The server stops or times out: the last 60 log lines are printed; the full log is `.lab/lab.log`.
- Port in use: `LAB_ARGS='--port 8123'`.

## Clean up

`rm -rf .lab` removes the server files and logs. `rm -rf capture` removes the snapshots (the baseline then has to be run again).
