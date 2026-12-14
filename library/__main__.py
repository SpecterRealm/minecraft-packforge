"""python3 -m library scan --pack liminal   fill the mod library from the pack's jars and configs (no game needed).
python3 -m library scan --jars DIR          the same for jars kept outside any pack (mods you are reviewing)."""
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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python3 -m library")
    ap.add_argument("cmd", choices=["scan"])
    ap.add_argument("--pack", default="liminal")
    ap.add_argument("--only", default="", help="comma-separated mod ids")
    ap.add_argument("--jars", help="a folder of jars that are not in a pack (default for the library: library/jars)")
    a = ap.parse_args(argv)
    ref = next((p for p in load_registry().packs if p.name == a.pack), None)
    if ref is None or ref.mc_dir is None:
        raise SystemExit(f"✗ no instance for pack '{a.pack}'")
    root = ref.workspace_dir.parent / "library"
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
