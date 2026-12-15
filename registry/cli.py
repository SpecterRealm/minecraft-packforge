"""packforge CLI:  python3 -m registry <command>

  instances            list packs, their repo, game instance and capture state
  import [--pack P]    copy the pack repo's capture and quest book into Pack Forge's workspace (the repo is only read)
  icons [--pack P]     resolve every item's icon from the instance's jars into the workspace
  export [--pack P]    build the export package from the pack's edits (workspace only)
  deploy [--pack P]    copy the package's KubeJS script into the pack's instance (test in game); --remove undoes it
  repo-import [--pack P] [--yes]   put the package into the pack repo with the pack's importer; dry run without --yes
  names [--pack P]     read item display names from the pack's instance jars into the workspace
  capture-hint [--pack P]   print the capture commands for a pack (instance path filled in)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from time import strftime, localtime

import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from . import RegistryError, load_registry, pack_status


def _find_mc_jar(prism_root: Path) -> Path | None:
    base = prism_root / "libraries" / "net" / "minecraft" / "client"
    found = sorted(base.rglob("*-extra.jar"), reverse=True) if base.is_dir() else []
    return found[0] if found else None


def cmd_instances(reg) -> int:
    print(f"config: {reg.source}   prism: {reg.prism_root}")
    if not reg.packs:
        print("no packs found. Create packforge.toml (see packforge.toml.example) or set CP_VERDANT_ROOT.")
        return 1
    for p in reg.packs:
        s = pack_status(p)
        snap = strftime("%Y-%m-%d %H:%M", localtime(s["snapshot_mtime"])) if s["has_snapshot"] else "none"
        inst = (f"{s['instance'] or 'mc_dir'} ({s['mod_jars']} jars)" if s["instance_exists"]
                else f"{s['instance'] or '-'} NOT FOUND" if s["instance"] else "-")
        if not s["has_snapshot"] and s["has_repo_snapshot"]:
            snap = "not imported"
        print(f"{p.name:<12} snapshot: {snap:<17} names: {'yes' if s['has_names'] else 'no ':<3} "
              f"textures: {'yes' if s['has_textures'] else 'no ':<3} instance: {inst}")
    return 0


def cmd_import(reg, pack: str) -> int:
    import shutil
    p = reg.get(pack)
    if not p.repo_snapshot_path.is_file():
        print(f"✗ no capture in the pack repo at {p.repo_snapshot_path}; run a capture first "
              f"(python3 -m registry capture-hint --pack {pack})", file=sys.stderr)
        return 1
    p.capture_dir.mkdir(parents=True, exist_ok=True)
    for name in ("current.json", "tier-violations.json"):
        src = p.repo_capture_dir / name
        if src.is_file():
            shutil.copyfile(src, p.capture_dir / name)
            print(f"✓ {src} → {p.capture_dir / name}")
    if p.repo_quests_dir.is_dir():
        if p.quests_dir.exists():
            shutil.rmtree(p.quests_dir)
        shutil.copytree(p.repo_quests_dir, p.quests_dir)
        print(f"✓ {p.repo_quests_dir} → {p.quests_dir}")
    return 0


def cmd_icons(reg, pack: str) -> int:
    import json
    from .icons import build_icons
    p = reg.get(pack)
    if not p.snapshot_path.is_file():
        print(f"✗ no snapshot in the workspace; run: python3 -m registry import --pack {pack}", file=sys.stderr)
        return 1
    if not p.mods_dir or not p.mods_dir.is_dir():
        print(f"✗ pack '{pack}' has no instance with a mods folder", file=sys.stderr)
        return 1
    items = json.loads(p.snapshot_path.read_text()).get("items", {})
    jars = ([j] if (j := _find_mc_jar(reg.prism_root)) else []) + sorted(p.mods_dir.glob("*.jar"))
    print(f"Indexing {len(jars)} jars …", flush=True)
    written, missing = build_icons(items, jars, p.textures_dir)
    (p.capture_dir / "icons-missing.json").write_text(json.dumps(sorted(missing), indent=0) + "\n")
    print(f"✓ {written:,} of {len(items):,} items have an icon → {p.textures_dir}\n"
          f"  {len(missing):,} without one, listed in {p.capture_dir / 'icons-missing.json'}")
    return 0


def _edits(p):
    from edits import EditStore
    return EditStore(p.edits_path).recipes


def cmd_export(reg, pack: str) -> int:
    import json
    import packexport as px
    p = reg.get(pack)
    meta = json.loads(p.snapshot_path.read_text()).get("meta", {}) if p.snapshot_path.is_file() else {}
    from edits import TagEditStore
    m = px.build_export(p.name, _edits(p), p.export_dir, meta, tag_edits=TagEditStore(p.tag_edits_path).tags)
    c = m["counts"]
    print(f"✓ export built in {p.export_dir}\n  {c['replace']} replaced, {c['add']} added, {c['delete']} retired, "
          f"{c['tags']} tags edited")
    return 0


def cmd_deploy(reg, pack: str, remove: bool) -> int:
    import packexport as px
    p = reg.get(pack)
    if not p.mc_dir:
        print(f"✗ pack '{pack}' has no instance; set instance= or mc_dir= in packforge.toml", file=sys.stderr)
        return 1
    if remove:
        print("✓ removed from the instance" if px.undeploy(p.mc_dir) else "nothing deployed in the instance")
        return 0
    print(f"✓ deployed to {px.deploy(p.export_dir, p.mc_dir)}\n  Start the instance (or run /reload) to test.")
    return 0


def cmd_repo_import(reg, pack: str, yes: bool) -> int:
    import packexport as px
    p = reg.get(pack)
    plan = px.repo_import(p.export_dir, p.importer, p.pack_dir, confirm=yes)
    if plan["applied"]:
        print(f"✓ wrote {plan['target']} (importer: {plan['adapter']}). Review and commit it in {p.repo}.")
    else:
        print(f"Dry run. With --yes this writes {plan['target']}"
              f"{' (replacing the existing file)' if plan['exists'] else ''} using importer '{plan['adapter']}'.")
    return 0


def cmd_names(reg, pack: str) -> int:
    from .lang import extract_names
    p = reg.get(pack)
    if not p.snapshot_path.is_file():
        print(f"✗ no snapshot in the workspace at {p.snapshot_path}; run: python3 -m registry import --pack {pack}",
              file=sys.stderr)
        return 1
    if not p.mods_dir or not p.mods_dir.is_dir():
        print(f"✗ pack '{pack}' has no instance with a mods folder; set instance= or mc_dir= in packforge.toml",
              file=sys.stderr)
        return 1
    named, total = extract_names(p.snapshot_path, p.mods_dir, p.names_path, _find_mc_jar(reg.prism_root))
    print(f"✓ {named:,} of {total:,} items named → {p.names_path}")
    return 0


def cmd_capture_hint(reg, pack: str) -> int:
    p = reg.get(pack)
    print(f"In {p.repo}:\n  make capture-install PACK={p.name}"
          + (f" LAB_INSTANCE='{p.mc_dir}'" if p.mc_dir else "")
          + f"\n  (open {p.instance or 'the instance'}, make a throwaway world, wait for [LABDUMP] done, quit)\n"
          f"  make capture-finish PACK={p.name}"
          + (f" LAB_INSTANCE='{p.mc_dir}'" if p.mc_dir else "")
          + f"\nThen, in Pack Forge:\n  python3 -m registry import --pack {p.name}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="packforge", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", help="path to packforge.toml")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("instances")
    for c in ("import", "icons", "names", "capture-hint", "export", "deploy", "repo-import"):
        sp = sub.add_parser(c)
        sp.add_argument("--pack", default="liminal")
        if c == "deploy":
            sp.add_argument("--remove", action="store_true", help="take the script out of the instance")
        if c == "repo-import":
            sp.add_argument("--yes", action="store_true", help="actually write into the pack repo")
    a = ap.parse_args(argv)
    try:
        reg = load_registry(a.config)
        if a.cmd == "instances":
            return cmd_instances(reg)
        if a.cmd == "import":
            return cmd_import(reg, a.pack)
        if a.cmd == "export":
            return cmd_export(reg, a.pack)
        if a.cmd == "deploy":
            return cmd_deploy(reg, a.pack, a.remove)
        if a.cmd == "repo-import":
            return cmd_repo_import(reg, a.pack, a.yes)
        if a.cmd == "icons":
            return cmd_icons(reg, a.pack)
        if a.cmd == "names":
            return cmd_names(reg, a.pack)
        return cmd_capture_hint(reg, a.pack)
    except RegistryError as e:
        print(f"✗ {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
