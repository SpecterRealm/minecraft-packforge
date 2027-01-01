#!/usr/bin/env python3
"""Make or update the workshop instance: a small Prism instance with the Pack Forge mod and the groups of
workshop/mods.toml that are on. Quit the game first, then: make workshop

The instance is made once from the source instance (game version, loader, memory, options); later runs only change
its mods. A jar put in by hand stays.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tomllib
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRISM = Path.home() / "Library/Application Support/PrismLauncher/instances"
PLACED = "workshop-mods.json"  # the jars this script put in, so that turning a group off takes them out again


def wanted(manifest: Path, source: Path, own: Path) -> list[Path]:
    """The jars of the groups that are on, the mod's own first. Raises when a pattern finds nothing."""
    out = [own]
    for name, group in tomllib.loads(manifest.read_text(encoding="utf-8"))["groups"].items():
        if not group["on"]:
            continue
        for pattern in group["mods"]:
            found = sorted((source / "minecraft/mods").glob(pattern))
            if len(found) != 1:
                raise ValueError(f"group {name}: {pattern} matches {len(found)} jars in {source.name}")
            out.append(found[0])
    return out


def create(instance: Path, source: Path) -> None:
    """Writes what a new instance needs; anything already there is left as it is."""
    game = instance / "minecraft"
    (game / "mods").mkdir(parents=True, exist_ok=True)
    cfg = instance / "instance.cfg"
    if not cfg.exists():
        changes = {"name": instance.name, "uuid": uuid.uuid4().hex, "PreLaunchCommand": "", "OverrideCommands": "false"}
        lines = []
        for line in (source / "instance.cfg").read_text(encoding="utf-8").split("[UI]")[0].splitlines():
            key = line.split("=", 1)[0]
            if key in ("totalTimePlayed", "lastTimePlayed", "lastLaunchTime"):
                continue
            lines.append(f"{key}={changes[key]}" if key in changes else line)
        cfg.write_text("\n".join(lines) + "\n", encoding="utf-8")
    for relative in ("mmc-pack.json", "minecraft/options.txt",
                     "minecraft/config/collapsiblegroups/collapsiblegroups.toml"):
        target = instance / relative
        if not target.exists() and (source / relative).exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / relative, target)


def sync(instance: Path, jars: list[Path]) -> tuple[list[str], list[str]]:
    """Puts these jars in and takes out those an earlier run put in. Returns the names added and removed."""
    mods = instance / "minecraft/mods"
    record = instance / PLACED
    before = set(json.loads(record.read_text(encoding="utf-8"))) if record.exists() else set()
    names = {jar.name for jar in jars}
    removed = sorted(n for n in before - names if (mods / n).exists())
    for name in removed:
        (mods / name).unlink()
    added = sorted(n for n in names if not (mods / n).exists())
    for jar in jars:
        shutil.copyfile(jar, mods / jar.name)
    record.write_text(json.dumps(sorted(names), indent=2) + "\n", encoding="utf-8")
    return added, removed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Make or update the workshop instance.")
    parser.add_argument("--source", type=Path, default=PRISM / "CP-Verdant-Dev")
    parser.add_argument("--instance", type=Path, default=PRISM / "PackForge-Workshop")
    args = parser.parse_args(argv)
    built = sorted((ROOT / "mod/build/libs").glob("packforge-*.jar"), key=lambda p: p.stat().st_mtime)
    if not built:
        print("✗ no jar yet: run `make mod-build`", file=sys.stderr)
        return 1
    try:
        jars = wanted(ROOT / "workshop/mods.toml", args.source, built[-1])
        create(args.instance, args.source)
        added, removed = sync(args.instance, jars)
    except (ValueError, OSError) as error:
        print(f"✗ {error}", file=sys.stderr)
        return 1
    print(f"✓ {args.instance.name}: {len(jars)} mods ({len(added)} added, {len(removed)} removed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
