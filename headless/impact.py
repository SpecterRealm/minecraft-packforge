"""What each run captured, what each mod added on its own, and what only appears when mods are together."""
from __future__ import annotations

import json
import os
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


def own_contribution(r: dict, runs: dict, base: dict) -> tuple[dict | None, list[str], list[str]]:
    """What a single-mod run adds beyond its dependencies: its additions minus what each dependency adds alone.
    Returns (counts or None when it is not a single-mod run or has no dependencies, dependencies, dependencies without a run)."""
    req = r["meta"].get("requested") or []
    mods = r["meta"].get("mods") or []
    if len(req) != 1 or len(mods) < 2:
        return None, [], []
    by_req = {(x["meta"].get("requested") or [None])[0]: x for x in runs.values() if len(x["meta"].get("requested") or []) == 1}
    deps = [m for m in mods if m != req[0]]
    have = [by_req[m] for m in deps if m in by_req and by_req[m]["meta"].get("ok")]
    missing = [m for m in deps if m not in by_req or not by_req[m]["meta"].get("ok")]
    own = {}
    for c, ids in r["keys"].items():
        covered = set(base.get(c, set()))
        for d in have:
            covered |= d["keys"].get(c, set())
        own[c] = len(ids - covered)
    return own, deps, missing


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
        own, deps, dmiss = own_contribution(r, runs, base)
        rows.append({"name": name, "mods": r["meta"].get("requested", r["meta"].get("mods", [])), "ok": r["meta"].get("ok"),
                     "problem": r["meta"].get("problem", ""), "total": {c: len(v) for c, v in r["keys"].items()},
                     "added": {c: len(v) for c, v in add.items()},
                     "log": logs.analyze(runs_dir / name / "server.log", set(r["meta"].get("mods", [])) | {"minecraft", "neoforge"}),
                     "own": own, "deps": deps, "deps_missing": dmiss,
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


def fingerprint(runs_dir: Path) -> list:
    """Name, size and mtime of every file summarize reads: cheap to take (stat only), and it changes whenever a run
    is added, removed or rewritten."""
    files = ["run.json", "server.log", *sorted({f for f, _ in CATS.values()})]
    out = []
    for d in sorted(e.path for e in os.scandir(runs_dir) if e.is_dir()):
        for f in files:
            try:
                st = os.stat(os.path.join(d, f))
                out.append([os.path.basename(d), f, st.st_size, st.st_mtime_ns])
            except OSError:
                pass
    return out


def summarize_cached(runs_dir: Path, cache_file: Path) -> dict:
    """summarize, kept on disk next to the pack: reading every run's capture takes seconds, the fingerprint
    a few milliseconds. The cache is rebuilt whenever any file it was built from changes."""
    fp = fingerprint(runs_dir)
    try:
        c = json.loads(Path(cache_file).read_text(encoding="utf-8"))
        if c.get("fingerprint") == fp:
            return c["summary"]
    except (OSError, ValueError, KeyError, AttributeError):
        pass
    text = json.dumps({"fingerprint": fp, "summary": summarize(runs_dir)})
    try:
        Path(cache_file).parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(cache_file).with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(cache_file)
    except OSError:
        pass
    return json.loads(text)["summary"]           # the same shape whether it came from disk or was just built
