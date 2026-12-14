"""python3 -m library scan --pack liminal   fill the mod library from the pack's jars and configs (no game needed).
python3 -m library scan --jars DIR          the same for jars kept outside any pack (mods you are reviewing).
python3 -m library review --jar PATH|--url URL [--accept-eula]
                                            add a mod for review: keep its jar, read it, run it headless alone and with
                                            the pack mods it says it works with, then show what it links to."""
import argparse
import sys
from pathlib import Path

from registry import load_registry

from .scan import config_options, record, scan_jar, scan_pack


def configs_from_runs(mod: str, runs: Path) -> list[dict]:
    """A review mod's config files as a headless run wrote them (the newest run that has them)."""
    import json
    for f in sorted(runs.glob("*/configs.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            files = json.loads(f.read_text(encoding="utf-8"))["data"].get("files", {})
        except (OSError, ValueError, KeyError):
            continue
        got = [{"file": name, "options": config_options(text), "from_run": f.parent.name} for name, text in files.items()
               if isinstance(text, str) and name.split("/")[-1].startswith((mod + "-", mod + ".", mod + "_"))]
        if got:
            return got
    return []


def review_mod(a, ref, root: Path) -> int:
    import shutil
    import urllib.request

    from headless import __main__ as headless_cli
    from headless import jars as jarmod

    from . import review as rv
    jars_dir = root / "jars"
    jars_dir.mkdir(parents=True, exist_ok=True)
    if a.url:
        name = a.url.split("?")[0].rstrip("/").split("/")[-1]
        if not name.endswith(".jar"):
            raise SystemExit("✗ the link should end in .jar (a direct download)")
        dest = jars_dir / name
        print(f"↓ {a.url}")
        with urllib.request.urlopen(a.url, timeout=120) as r, open(dest, "wb") as f:
            shutil.copyfileobj(r, f)
    elif a.jar:
        dest = jars_dir / Path(a.jar).name
        if Path(a.jar).resolve() != dest.resolve():
            shutil.copyfile(a.jar, dest)
    else:
        raise SystemExit("✗ give --jar or --url")
    recs = scan_jar(dest)
    if not recs:
        raise SystemExit(f"✗ {dest.name} is not a NeoForge or Forge mod")
    main_rec = recs[0]
    mod = main_rec["id"]
    from . import update
    for r in recs:
        record(root, {**r, "configs": [], "addons": []}, "review")
    if not update(root, mod).get("status"):
        update(root, mod, {"status": "to review"})
    print(f"✓ read {dest.name}: {main_rec['name']} {main_rec['version']} ({main_rec.get('loader')}, Minecraft {main_rec.get('mc') or '?'})")
    pack_ids = set(jarmod.index(ref.mc_dir / "mods"))
    friends = sorted({d["id"] for d in main_rec["deps"] if d["id"] in pack_ids} | {m for m in main_rec.get("works_with", {}) if m in pack_ids})
    if not a.accept_eula:
        print("Headless runs need you to accept the Minecraft EULA (https://aka.ms/MinecraftEULA). Run again with --accept-eula.")
        return 0
    runs = [(f"review-{mod}", [mod])]
    if friends:
        runs.append((f"review-{mod}-with", [mod, *friends[:6]]))
    for name, mods in runs:
        headless_cli.main(["run", "--pack", ref.name, "--name", name, "--mods", ",".join(mods), "--extra-jars", str(jars_dir),
                           "--with-config", "--accept-eula"])
    main_rec["configs"] = configs_from_runs(mod, ref.workspace_dir / "headless")
    record(root, {**main_rec, "addons": []}, "review")
    d = rv.load(mod, ref.workspace_dir / "headless")
    if d:
        links = rv.links(d["recipes"], mod, pack_ids, {})
        print(f"✓ {len(d['items'])} items, {len(d['recipes'])} recipes" + (f"; its recipes use: {', '.join(f'{m} ({n})' for m, n in links)}" if links else ""))
    print(f"See it in Pack Forge: Mods → Library only, or http://localhost:7420/#mod/{mod}")
    return 0


def upgrade_check(ref, root: Path) -> int:
    """Ask Modrinth which of the pack's jars have builds for newer Minecraft versions (metadata only), saved for Pack Forge."""
    import json

    from headless import jars as jarmod

    from . import modrinth
    mods_dir = ref.mc_dir / "mods"
    by_jar: dict[str, list[str]] = {}
    for mid, info in jarmod.index(mods_dir).items():
        by_jar.setdefault(Path(info["jar"]).name, []).append(mid)
    try:
        current = json.loads((ref.workspace_dir / "capture" / "mod" / "items.json").read_text(encoding="utf-8")).get("minecraft", "")
    except (OSError, ValueError):
        current = ""
    if not current:
        raise SystemExit("✗ no capture: Minecraft version unknown")
    print(f"Asking Modrinth about {len(by_jar)} jars (Minecraft {current}, metadata only)…")
    res = modrinth.check(mods_dir, by_jar, current)
    out = root / "upgrade" / f"{ref.name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=1), encoding="utf-8")
    known = sum(1 for j in res["jars"].values() if j["project"])
    print(f"✓ {known} of {len(by_jar)} jars are on Modrinth")
    for mc, got in res["targets"].items():
        print(f"  {mc}: {len(got)} have a build")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python3 -m library")
    ap.add_argument("cmd", choices=["scan", "review", "upgrade"])
    ap.add_argument("--jar", help="review: a jar on disk")
    ap.add_argument("--url", help="review: a direct download link to the jar (you choose it; it is saved in library/jars)")
    ap.add_argument("--accept-eula", action="store_true", help="review: you accept the Minecraft EULA for the headless runs")
    ap.add_argument("--pack", default="liminal")
    ap.add_argument("--only", default="", help="comma-separated mod ids")
    ap.add_argument("--jars", help="a folder of jars that are not in a pack (default for the library: library/jars)")
    a = ap.parse_args(argv)
    ref = next((p for p in load_registry().packs if p.name == a.pack), None)
    if ref is None or ref.mc_dir is None:
        raise SystemExit(f"✗ no instance for pack '{a.pack}'")
    root = ref.workspace_dir.parent / "library"
    if a.cmd == "review":
        return review_mod(a, ref, root)
    if a.cmd == "upgrade":
        return upgrade_check(ref, root)
    if a.jars:
        recs = {}
        for jar in sorted(Path(a.jars).glob("*.jar")):
            for r in scan_jar(jar):
                recs.setdefault(r["id"], {**r, "configs": [], "addons": []})
        for r in recs.values():
            r["configs"] = configs_from_runs(r["id"], ref.workspace_dir / "headless")
            record(root, r, "review")
        print(f"✓ {len(recs)} mods from {a.jars} into {root / 'mods'}")
        return 0
    recs = scan_pack(ref.mc_dir)
    only = {x for x in a.only.split(",") if x}
    n = 0
    for r in recs.values():
        if not only or r["id"] in only:
            record(root, r, a.pack)
            n += 1
    print(f"✓ {n} mods scanned into {root / 'mods'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
