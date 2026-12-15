"""Headless captures.

  python3 -m headless setup   [--pack liminal] [--neoforge 21.1.268] [--java PATH]   install one NeoForge server (downloads it)
  python3 -m headless mods    --pack liminal                                         the mods in the pack's mods folder
  python3 -m headless run     --pack liminal --name X --mods a,b [--with-config] --accept-eula
  python3 -m headless run     ... --set "config/x-common.toml:section.key=40" [--control NAME]   change a setting for this run
  python3 -m headless sweep   --pack liminal --mods a --sweep "config/x-common.toml:section.key=1|2|4" --with-config --accept-eula
  python3 -m headless series  --pack liminal --mods a,b,c|all --mode each|cumulative|pairs|related|all --jobs 2 --accept-eula
  python3 -m headless summary --pack liminal                                         what each run captured and added

Mods are chosen by mod id; the jars they need are pulled in with their required dependencies. Every series starts with a
baseline run (just the Pack Forge mod) that the others are compared against.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import glob
import itertools
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from headless import impact, jars, overrides, runner  # noqa: E402
from registry.config import load_registry  # noqa: E402

BASE = ROOT / "workspace" / "headless" / "server"
RUNS = ROOT / "workspace" / "headless" / "runs"


def find_java(explicit: str | None) -> str:
    """Minecraft 1.21 needs Java 21: the given one, $PACKFORGE_JAVA, `java` if it is 21+, or one Gradle downloaded."""
    cands = [explicit, os.environ.get("PACKFORGE_JAVA"), "java", *sorted(glob.glob(os.path.expanduser("~/.gradle/jdks/*/**/bin/java"), recursive=True))]
    for c in filter(None, cands):
        try:
            out = subprocess.run([c, "-version"], capture_output=True, text=True, timeout=20).stderr
        except (OSError, subprocess.SubprocessError):
            continue
        m = re.search(r'version "(\d+)', out)
        if m and int(m.group(1)) >= 21:
            return c
    raise SystemExit("✗ no Java 21 found. Pass --java <path> or set PACKFORGE_JAVA.")


def pack(name: str):
    ref = next((p for p in load_registry().packs if p.name == name), None)
    if ref is None or ref.mc_dir is None or not (ref.mc_dir / "mods").is_dir():
        raise SystemExit(f"✗ no mods folder for pack '{name}' (see: python3 -m registry instances)")
    return ref


def neoforge_version(mc_dir: Path) -> str | None:
    try:
        comps = json.loads((mc_dir.parent / "mmc-pack.json").read_text())["components"]
        return next(c["version"] for c in comps if c.get("uid") == "net.neoforged")
    except (OSError, ValueError, KeyError, StopIteration):
        return None


def packforge_jar() -> Path:
    found = sorted((ROOT / "mod" / "build" / "libs").glob("packforge-*.jar"), key=lambda p: p.stat().st_mtime)
    if not found:
        raise SystemExit("✗ no Pack Forge jar yet: run `make mod-build`")
    return found[-1]


def primary_ids(idx: dict) -> list[str]:
    """One mod id per jar (a jar can bundle several mods), skipping Pack Forge itself."""
    seen, out = set(), []
    for mid, m in sorted(idx.items()):
        if m["jar"] in seen or mid == "packforge":
            continue
        seen.add(m["jar"])
        out.append(mid)
    return out


def plan(mode: str, ids: list[str]) -> list[tuple[str, list[str], list[str] | None]]:
    """[(run name, mod ids, parts)] for a series, after the baseline."""
    if mode == "all":
        return [("all", ids, None)]
    if mode == "each":
        return [(m, [m], None) for m in ids]
    if mode == "cumulative":
        return [("+".join(ids[:i + 1]) if i < 3 else f"first-{i + 1}-{ids[i]}", ids[:i + 1], None) for i in range(len(ids))]
    if mode == "pairs":
        return [(m, [m], None) for m in ids] + [(f"{a}+{b}", [a, b], [a, b]) for a, b in itertools.combinations(ids, 2)]
    raise SystemExit(f"✗ unknown mode {mode}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["setup", "mods", "run", "series", "summary", "sweep"])
    ap.add_argument("--pack", default="liminal")
    ap.add_argument("--name")
    ap.add_argument("--mods", default="")
    ap.add_argument("--mode", default="each")
    ap.add_argument("--neoforge")
    ap.add_argument("--java")
    ap.add_argument("--with-config", action="store_true", help="copy the pack's config, defaultconfigs and kubejs into each run")
    ap.add_argument("--accept-eula", action="store_true", help="you accept the Minecraft EULA (https://aka.ms/MinecraftEULA) for these server runs")
    ap.add_argument("--set", action="append", default=[], dest="sets", metavar="PATH:KEY=VALUE")
    ap.add_argument("--control", help="name of the run without the change, to compare against")
    ap.add_argument("--sweep", metavar="PATH:KEY=V1|V2|V3", help="one run per value, plus a control without the change")
    ap.add_argument("--jobs", type=int, default=1, help="servers to run at the same time (each needs about 3 GB of memory)")
    ap.add_argument("--min-links", type=int, default=3, help="mode related: recipes a pair must share to be run together")
    ap.add_argument("--extra-jars", action="append", default=[], metavar="DIR",
                    help="also use the jars in this folder, e.g. workspace/library/jars for mods you are reviewing")
    ap.add_argument("--with-trades", action="store_true", help="also capture villager trades (slow)")
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--force", action="store_true", help="redo runs that already have a result")
    a = ap.parse_args(argv)
    ref = pack(a.pack)
    out = ref.workspace_dir / "headless"

    if a.cmd == "summary":
        s = impact.summarize(out) if out.is_dir() else {"runs": [], "interactions": []}
        for r in s["runs"]:
            print(f"{r['name']:<28} ok={r['ok']!s:<5} " + " ".join(f"{c}+{n}" for c, n in r["added"].items() if n) + (f"  ✗ {r['problem']}" if r["problem"] else ""))
        for i in s["interactions"]:
            print(f"together {i['name']}: {i['only_together']}")
        return 0
    if a.cmd == "setup":
        v = a.neoforge or neoforge_version(ref.mc_dir)
        if not v:
            raise SystemExit("✗ pass --neoforge <version> (could not read it from the instance)")
        runner.install_server(BASE, v, find_java(a.java))
        print(f"✓ NeoForge {v} server installed in {BASE}")
        return 0

    idx = jars.index(ref.mc_dir / "mods")
    for d in a.extra_jars:                         # jars kept outside the pack (mods under review): the pack's own win
        for mid, info in jars.index(Path(d)).items():
            idx.setdefault(mid, info)
    if a.cmd == "mods":
        for mid, m in sorted(idx.items()):
            print(f"{mid:<34} {m['version']:<22} {Path(m['jar']).name}")
        print(f"{len(idx)} mods")
        return 0

    if not a.accept_eula:
        raise SystemExit("✗ server runs need --accept-eula (it means you accept the Minecraft EULA, https://aka.ms/MinecraftEULA)")
    java = find_java(a.java)
    ids = [m for m in a.mods.split(",") if m]
    cfg = ref.mc_dir if a.with_config else None
    if a.cmd == "series" and a.mods.strip() == "all":
        ids = primary_ids(idx)                              # every mod in the folder, once per jar
    runs = [("baseline", [], None)] if a.cmd == "series" else []
    if a.cmd == "series" and a.mode == "related":
        from headless import related
        rec = ref.workspace_dir / "capture" / "mod" / "recipes.json"
        try:
            recipes = json.loads(rec.read_text(encoding="utf-8"))["data"]["recipes"]
        except (OSError, ValueError, KeyError):
            raise SystemExit("✗ mode related reads the full pack's recipes: collect one first (make mod-collect)")
        found = related.pairs(recipes, set(ids), a.min_links)
        runs += [(m, [m], None) for m in ids] + [(f"{x}+{y}", [x, y], [x, y]) for x, y, _ in found]
    else:
        runs += plan(a.mode, ids) if a.cmd == "series" else [(a.name or "run", ids, None)]
    extra: dict[str, dict] = {}
    if a.cmd == "sweep":
        if not a.sweep:
            raise SystemExit("✗ sweep needs --sweep PATH:KEY=V1|V2|V3")
        path, _, rest = a.sweep.partition(":")
        key, eq, values = rest.partition("=")
        if not path or not key or not eq:
            raise SystemExit("✗ sweep needs --sweep PATH:KEY=V1|V2|V3, e.g. config/x-common.toml:common.tickRate=10|20|40")
        label = "+".join(ids) or "base"
        control = f"{label}-control"
        runs = [(control, ids, None)]
        for v in values.split("|"):
            n = f"{label}-{key.split('.')[-1]}-{v}"
            runs.append((n, ids, None))
            extra[n] = {"sets": [f"{path}:{key}={v}"], "control": control}
    elif a.sets:
        extra[runs[-1][0]] = {"sets": a.sets, "control": a.control}
    if a.cmd == "series" and a.mode == "all" and not ids:
        runs = [("baseline", [], None), ("all", sorted(m for m in idx if m != "packforge"), None)]
    todo = []
    for name, mods, parts in runs:
        done = out / name / "run.json"
        if done.exists() and not a.force and json.loads(done.read_text()).get("ok"):
            print(f"· {name}: already captured")
            continue
        todo.append((name, mods, parts))
    print(f"{len(todo)} runs to do, about {len(todo) * 30 // 60 // max(a.jobs, 1)} min at {a.jobs} at a time.", flush=True)
    pf, lock, slots = packforge_jar(), threading.Lock(), list(range(max(a.jobs, 1)))

    def work(item):
        name, mods, parts = item
        with lock:
            slot = slots.pop()
        try:
            t0 = time.time()
            meta = runner.one_run(name, mods, idx, base=BASE, runs_dir=RUNS, out_dir=out, packforge_jar=pf, java=java,
                                  config_from=cfg, accept_eula=a.accept_eula, timeout=a.timeout, parts=parts,
                                  sets=extra.get(name, {}).get("sets"), control=extra.get(name, {}).get("control"),
                                  port=25600 + slot if a.jobs > 1 else None, trades=a.with_trades)
            with lock:
                print(f"{time.strftime('%H:%M:%S')} {'✓' if meta.get('ok') else '✗'} {name} ({int(time.time() - t0)}s)"
                      + ("" if meta.get("ok") else " " + str(meta.get("problem", "failed"))), flush=True)
            return meta
        finally:
            with lock:
                slots.append(slot)

    # the baseline (and a control) first and alone: everything else is compared against it
    head = [t for t in todo if t[0] in ("baseline",) or t[0].endswith("-control")]
    for t in head:
        work(t)
    rest = [t for t in todo if t not in head]
    if a.jobs > 1:
        with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
            list(pool.map(work, rest))
    else:
        for t in rest:
            work(t)
    print(f"Done. See: python3 -m headless summary --pack {a.pack}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
