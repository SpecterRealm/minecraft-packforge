#!/usr/bin/env python3
"""Make or update the workshop instance: a small Prism instance with the Pack Forge mod and the groups of
workshop/mods.toml that are on. Quit the game first, then: make workshop

The instance is made once from the source instance (game version, loader, memory, options); later runs only change
its mods and puts the play settings back. A jar put in by hand stays.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tomllib
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRISM = Path.home() / "Library/Application Support/PrismLauncher/instances"
TITLE = "Pack Forge Workshop"
ICON = "packforge_workshop"
PLACED = "workshop-mods.json"  # the jars this script put in, so that turning a group off takes them out again
GUI_SCALE = 2
PLACED_FILES = "workshop-files.json"  # the same record for the files that come with a group
# the same as the Verdant dev launch writes, so the two look alike side by side
WINDOW = (1920, 1080)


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


def files(manifest: Path, source: Path) -> list[str]:
    """The files that go with the groups that are on, as paths in the game folder. Raises when one is missing."""
    out = []
    for name, group in tomllib.loads(manifest.read_text(encoding="utf-8"))["groups"].items():
        for relative in group.get("files", []) if group["on"] else []:
            if not (source / "minecraft" / relative).is_file():
                raise ValueError(f"group {name}: {source.name} has no {relative}")
            out.append(relative)
    return out


def copy_files(instance: Path, source: Path, wanted_now: list[str]) -> None:
    """Puts these files in and takes out those an earlier run put in."""
    game = instance / "minecraft"
    record = instance / PLACED_FILES
    before = json.loads(record.read_text(encoding="utf-8")) if record.exists() else []
    for relative in set(before) - set(wanted_now):
        (game / relative).unlink(missing_ok=True)
    for relative in wanted_now:
        (game / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / "minecraft" / relative, game / relative)
    record.write_text(json.dumps(sorted(wanted_now), indent=2) + "\n", encoding="utf-8")


def create(instance: Path, source: Path) -> None:
    """Writes what a new instance needs; anything already there is left as it is."""
    game = instance / "minecraft"
    (game / "mods").mkdir(parents=True, exist_ok=True)
    cfg = instance / "instance.cfg"
    if not cfg.exists():
        changes = {"name": TITLE, "uuid": uuid.uuid4().hex, "PreLaunchCommand": "", "OverrideCommands": "false"}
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


def brand(instance: Path, icons: Path) -> None:
    """Names the instance and gives it the Pack Forge icon, and marks it so the mod shows the workshop's start screen."""
    icons.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "brand/app-icons/app-icon-dark-128.png", icons / f"{ICON}.png")
    cfg = instance / "instance.cfg"
    changes = {"name": TITLE, "iconKey": ICON}
    lines = cfg.read_text(encoding="utf-8").splitlines()
    cfg.write_text("\n".join(f"{k}={changes[k]}" if (k := line.split("=", 1)[0]) in changes else line
                             for line in lines) + "\n", encoding="utf-8")
    marker = instance / "minecraft/config/packforge/workshop"
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("The mod shows the workshop's start screen in an instance that has this file.\n", encoding="utf-8")


def capture_off(game: Path) -> None:
    """The mod captures pack data on every join unless told not to; nothing reads it from the workshop."""
    settings = game / "config/packforge.properties"
    lines = settings.read_text(encoding="utf-8").splitlines() if settings.exists() else []
    lines = [line for line in lines if not line.startswith("auto=")] + ["auto="]
    settings.write_text("\n".join(lines) + "\n", encoding="utf-8")


def starter_quests(game: Path) -> None:
    """A few plain Minecraft quests to try the tools on, only where there are none: edits in the game stay."""
    quests = game / "config/ftbquests/quests"
    if not any(quests.glob("chapters/*.snbt")):
        shutil.copytree(ROOT / "workshop/quests", quests, dirs_exist_ok=True)


def patch(path: Path, separator: str, values: dict[str, str]) -> None:
    """Sets these keys in a file of `key<separator>value` lines; other lines stay."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    left = dict(values)
    out = []
    for line in lines:
        key = line.split(separator, 1)[0]
        out.append(f"{key}{separator}{left.pop(key)}" if key in left else line)
    out += [f"{key}{separator}{value}" for key, value in left.items()]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def play_settings(instance: Path, gui: int) -> None:
    """Puts the window and GUI scale back on every run, so that a change made while testing does not linger."""
    width, height = (str(side) for side in WINDOW)
    patch(instance / "minecraft/options.txt", ":", {
        "guiScale": str(gui), "fullscreen": "false", "overrideWidth": width, "overrideHeight": height,
        "soundCategory_music": "0.0",
    })
    # NeoForge's own loading window crashes Apple's OpenGL driver now and then, before any mod has loaded
    patch(instance / "minecraft/config/fml.toml", " = ", {"earlyWindowControl": "false"})
    patch(instance / "instance.cfg", "=", {
        "OverrideWindow": "true", "LaunchMaximized": "false",
        "MinecraftWinWidth": width, "MinecraftWinHeight": height,
    })


def prism_running() -> bool:
    return subprocess.call(["pgrep", "-q", "-i", "prismlauncher"]) == 0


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
        # swapped in whole: a running game may be reading the old jar
        part = mods / (jar.name + ".part")
        shutil.copyfile(jar, part)
        part.replace(mods / jar.name)
    record.write_text(json.dumps(sorted(names), indent=2) + "\n", encoding="utf-8")
    return added, removed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Make or update the workshop instance.")
    parser.add_argument("--source", type=Path, default=PRISM / "CP-Verdant-Dev")
    parser.add_argument("--instance", type=Path, default=PRISM / "PackForge-Workshop")
    parser.add_argument("--gui", type=int, default=GUI_SCALE, help="GUI scale for this run; 0 is Auto")
    args = parser.parse_args(argv)
    built = sorted((ROOT / "mod/build/libs").glob("packforge-*.jar"), key=lambda p: p.stat().st_mtime)
    if not built:
        print("✗ no jar yet: run `make mod-build`", file=sys.stderr)
        return 1
    try:
        jars = wanted(ROOT / "workshop/mods.toml", args.source, built[-1])
        create(args.instance, args.source)
        brand(args.instance, args.instance.parent.parent / "icons")
        added, removed = sync(args.instance, jars)
        copy_files(args.instance, args.source, files(ROOT / "workshop/mods.toml", args.source))
        capture_off(args.instance / "minecraft")
        starter_quests(args.instance / "minecraft")
        play_settings(args.instance, args.gui)
    except (ValueError, OSError) as error:
        print(f"✗ {error}", file=sys.stderr)
        return 1
    print(f"✓ {args.instance.name}: {len(jars)} mods ({len(added)} added, {len(removed)} removed)")
    if prism_running():
        print("! Prism is open and may put the old name and icon back: quit Prism, then run this again")
    return 0


if __name__ == "__main__":
    sys.exit(main())
