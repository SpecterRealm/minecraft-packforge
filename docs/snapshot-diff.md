# Snapshot diff

Compares two schema 3 snapshot files and reports added, removed and changed items, recipes, tags and sources. Implemented by `tools/snapshot-diff/` (monorepo root).

## Status

Written and tested (CP-440). Make targets added to `packs/liminal/Makefile`.

## Default comparisons

Run from `packs/liminal/`:

```
make diff-current-vs-previous
```

What the last snapshot change did — compares `capture/current.json` to `capture/previous.json`.

```
make diff-current-vs-baseline
```

How far the pack has moved from unedited mods — compares `capture/current.json` to `capture/baseline.json`.

Both require `capture/` files to exist. Run `make lab-dump` first if they are absent.

## Direct usage

```
python3 ../../tools/snapshot-diff/diff.py <a.json> <b.json> [--format text|json] [--label STR]
```

| Flag | Default | Meaning |
|------|---------|---------|
| `--format text` | default | Human-readable summary |
| `--format json` | | Machine-readable dict |
| `--label STR` | filename pair | Heading for text output |

Both files must be schema 3 snapshots (`"schema": 3`).

## What it reports

For each section:

| Symbol | Meaning |
|--------|---------|
| `+N`   | N entries added in B |
| `-N`   | N entries removed in B |
| `~N`   | N entries changed |

Sections: `items`, `recipes`, `tags.item`, `tags.block`, `tags.fluid`, `sources.block`, `sources.entity`, `sources.chest`, `sources.fishing`, `sources.archaeology`, `sources.other`.

For items changed it shows which fields changed (`mod`, `stack`, or `tags`). For tags changed it shows added and removed members. For recipes and sources it shows the id and type (recipes) or table id (sources).

## Running the tests

```
python3 -m unittest discover -s tools/snapshot-diff/tests -v
```

From the monorepo root. No dependencies beyond the standard library.
