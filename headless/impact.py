"""What each run captured, what each mod added on its own, and what only appears when mods are together."""
from __future__ import annotations

import json
from pathlib import Path

from . import logs

# category -> (file, how to read the ids out of its "data")
CATS = {
    "items": ("items.json", lambda d: {i["id"] for i in d.get("items", [])}),
    "blocks": ("blocks.json", lambda d: {i["id"] for i in d.get("blocks", [])}),
    "fluids": ("fluids.json", lambda d: {i["id"] for i in d.get("fluids", [])}),
    "entities": ("entities.json", lambda d: {i["id"] for i in d.get("entities", [])}),
    "biomes": ("biomes.json", lambda d: {i["id"] for i in d.get("biomes", [])}),
    "recipes": ("recipes.json", lambda d: set(d.get("recipes", {}))),
    "loot_tables": ("loot.json", lambda d: set(d.get("tables", {}))),
    "advancements": ("advancements.json", lambda d: set(d.get("advancements", {}))),
    "structures": ("worldgen.json", lambda d: {i["id"] for i in d.get("structures", [])}),
    "ores": ("worldgen.json", lambda d: {i["id"] for i in d.get("ores", [])}),
    "enchantments": ("enchants.json", lambda d: {i["id"] for i in d.get("enchantments", [])}),
    # trades are not diffed: villagers pick listings at random, so even 48 samples miss rare ones and fake an 'added'
    "registry_entries": ("registries.json", lambda d: {f"{r}|{i}" for kind in ("builtin", "dynamic") for r, v in d.get(kind, {}).items() for i in v.get("ids", [])}),
    "tags": ("tags.json", lambda d: {f"{kind}:{t}" for kind, tags in d.items() if isinstance(tags, dict) for t in tags}),
}


def keysets(run_dir: Path) -> dict[str, set]:
    out: dict[str, set] = {}
    for cat, (fname, read) in CATS.items():
        try:
            out[cat] = read(json.loads((Path(run_dir) / fname).read_text(encoding="utf-8")).get("data", {}))
        except (OSError, ValueError):
            out[cat] = set()
    return out


def added(run: dict[str, set], base: dict[str, set]) -> dict[str, set]:
    return {c: run[c] - base.get(c, set()) for c in run}


def only_together(both: dict, a: dict, b: dict, base: dict) -> dict[str, set]:
    """Ids present when two mods are loaded together that neither brings alone (compat recipes, merged tags, ...)."""
    return {c: both[c] - a.get(c, set()) - b.get(c, set()) - base.get(c, set()) for c in both}


def versus(run: dict[str, set], control: dict[str, set]) -> dict[str, dict]:
    """What a config change did: ids that appeared and ids that vanished compared with the run that did not have it."""
    out = {}
    for c in run:
        add, gone = len(run[c] - control.get(c, set())), len(control.get(c, set()) - run[c])
        if add or gone:
            out[c] = {"added": add, "removed": gone}
    return out


def summarize(runs_dir: Path) -> dict:
    """Reads every run under runs_dir (each a folder with run.json and the capture files). The run named baseline is the reference."""
    runs = {}
    for d in sorted(p for p in Path(runs_dir).iterdir() if p.is_dir()):
        try:
            meta = json.loads((d / "run.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            meta = {"mods": []}
        runs[d.name] = {"meta": meta, "keys": keysets(d)}
    base = runs.get("baseline", {}).get("keys", {c: set() for c in CATS})
    rows = []
    for name, r in runs.items():
        add = added(r["keys"], base)
        rows.append({"name": name, "mods": r["meta"].get("requested", r["meta"].get("mods", [])), "ok": r["meta"].get("ok"),
                     "problem": r["meta"].get("problem", ""), "total": {c: len(v) for c, v in r["keys"].items()},
                     "added": {c: len(v) for c, v in add.items()},
                     "log": logs.analyze(runs_dir / name / "server.log", set(r["meta"].get("mods", [])) | {"minecraft", "neoforge"}),
                     "set": r["meta"].get("set", []), "control": r["meta"].get("control"),
                     "versus": versus(r["keys"], runs[r["meta"]["control"]]["keys"]) if r["meta"].get("control") in runs else {}})
    inter = []
    for name, r in runs.items():
        parts = r["meta"].get("parts")
        if parts and len(parts) == 2 and all(p in runs for p in parts):
            ex = only_together(r["keys"], runs[parts[0]]["keys"], runs[parts[1]]["keys"], base)
            inter.append({"name": name, "parts": parts, "only_together": {c: len(v) for c, v in ex.items() if v},
                          "examples": {c: sorted(v)[:8] for c, v in ex.items() if v}})
    return {"runs": rows, "interactions": inter}
