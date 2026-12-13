# Pack Forge

Local web GUI for browsing a Colony Protocol modpack: search 27k items, explore recipe trees, check tier assignments, and audit quests. Design: CP-641.

## Running

```
make serve          # http://localhost:7420
```

Reads pack data from a [minecraft-modpack-cp-verdant](https://github.com/MichaelHeaton/minecraft-modpack-cp-verdant) checkout.

**Default location:** `~/Projects/specterrealm/minecraft-modpack-cp-verdant`  
**Override:** `--verdant-root PATH` flag or `CP_VERDANT_ROOT=PATH` env var

```
python3 server.py --pack liminal --verdant-root /path/to/cp-verdant
```

Needs `packs/liminal/capture/current.json` in the cp-verdant repo. If missing:

```sh
# In the cp-verdant repo:
make capture-install PACK=liminal
# open the game, open a throwaway world, wait for export, quit
make capture-finish PACK=liminal
```

## Files

- `server.py` — Python stdlib HTTP server + JSON API
- `static/index.html` — single-page SPA front end
- `brand/` — brand package (colours, fonts, tokens); see `brand/BRAND-NOTE.md`
- `analysis/` — the analysis engine (item graph, tiers, layers, lanes, purpose, load report); see `analysis/README.md`
- `capture/` — the capture tool (headless server or in-instance exporter → schema 3 snapshot); runbook `docs/capture.md`
- `snapshot_diff/` — diff two schema 3 snapshots; runbook `docs/snapshot-diff.md`

The tool code lives here; the pack data it reads (milestones, mod assignment, quests, snapshots) stays in cp-verdant (PF-4).

## Status

Prototype (scope 1 of 5). Layer numbers are a rough BFS approximation; CP-642 is the real layer engine. Item names are derived from IDs (no locale file yet).

## CI

`make check` runs the lint gate and unit tests, as `.woodpecker/checks.yaml` does on every pull request. Releases: tag `v<semver>` on `main`. See [docs/ci.md](docs/ci.md).
