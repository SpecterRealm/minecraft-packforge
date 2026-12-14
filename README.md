# Pack Forge

Local web GUI for browsing a Colony Protocol modpack: search 27k items, explore recipe trees, check tier assignments, and audit quests. Design: CP-641.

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

## Where things live

Pack Forge never writes into a pack's repo on its own. Everything it produces or you edit goes in `workspace/<pack>/` inside this repo (git-ignored; set `[workspace] root` in `packforge.toml` to move it):

```
workspace/liminal/
  capture/        current.json (imported), names.json, textures/, icons-missing.json
  edits/recipe-edits.json     your recipe changes (edited, custom, retired)
  milestones.json             tier board edits
  export/                     the package: manifest.json, recipes.json, kubejs/server_scripts/packforge_recipes.js
```

Getting changes out is two separate, deliberate steps, both on the **Export** tab (or `python3 -m registry export|deploy|repo-import`):

1. **Test in the game:** `deploy` copies the script into the pack's Prism instance. `deploy --remove` takes it out again (do this before running a capture).
2. **Update the pack repo:** `repo-import` writes the script where that repo's layout wants it, using the pack's `importer` (`cp-verdant` is built in; add others in `packexport/__init__.py`). It is a dry run unless you pass `--yes`, and you review and commit in the pack repo yourself.

## Files

- `server.py` — Python stdlib HTTP server + JSON API
- `static/index.html` — single-page SPA front end
- `brand/` — brand package (colours, fonts, tokens); see `brand/BRAND-NOTE.md`
- `registry/` — packforge.toml loader, workspace layout, instance discovery, item names and icons from the mod jars
- `edits/` — recipe edits (edited, custom, retired), stored apart from the capture
- `packexport/` — export package, deploy to an instance, repo import adapters
- `analysis/` — the analysis engine (item graph, tiers, layers, lanes, purpose, load report); see `analysis/README.md`
- `capture/` — the capture tool (headless server or in-instance exporter → schema 3 snapshot); runbook `docs/capture.md`
- `snapshot_diff/` — diff two schema 3 snapshots; runbook `docs/snapshot-diff.md`

The tool code lives here; the pack data it reads (milestones, mod assignment, quests, snapshots) stays in cp-verdant (PF-4).

## Status

Prototype (scope 1 of 5). Layer numbers are a rough BFS approximation; CP-642 is the real layer engine. Item names come from `capture/names.json` (`make names`); items without a lang entry fall back to a name derived from the ID.

## CI

`make check` runs the lint gate and unit tests, as `.woodpecker/checks.yaml` does on every pull request. Releases: tag `v<semver>` on `main`. See [docs/ci.md](docs/ci.md).
