#!/usr/bin/env python3
"""Put the Pack Forge mod into a pack's dev instance, collect what it wrote, and take it out again.

  modctl.py build
  modctl.py install --pack liminal [--auto jei] [--exit]
  modctl.py collect --pack liminal
  modctl.py remove  --pack liminal

install copies the jar into the instance's mods folder and writes config/packforge.properties; start the instance and
open a throwaway single-player world (the auto exporters run when their data exists, and quit the game if --exit was given).
collect copies <instance>/packforge/*.json into workspace/<pack>/capture/mod/. remove deletes the jar and the config.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from registry.config import load_registry  # noqa: E402

JAR_GLOB = "packforge-*.jar"


def jar() -> Path | None:
    found = sorted((HERE / "build" / "libs").glob(JAR_GLOB), key=lambda p: p.stat().st_mtime)
    return found[-1] if found else None


def build() -> int:
    return subprocess.call([str(HERE / "gradlew"), "build", "-q"], cwd=HERE)


def mc_dir(pack: str) -> Path | None:
    reg = load_registry()
    ref = next((p for p in reg.packs if p.name == pack), None)
    if ref is None or ref.mc_dir is None or not ref.mc_dir.is_dir():
        print(f"✗ no instance folder for pack '{pack}' (see: python3 -m registry instances)", file=sys.stderr)
        return None
    return ref.mc_dir


def install(pack: str, auto: str, exit_after: bool) -> int:
    mc = mc_dir(pack)
    j = jar()
    if mc is None:
        return 1
    if j is None:
        print("✗ no jar yet: run `make mod-build`", file=sys.stderr)
        return 1
    for old in (mc / "mods").glob(JAR_GLOB):
        old.unlink()
    shutil.copyfile(j, mc / "mods" / j.name)
    cfg = mc / "config" / "packforge.properties"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(f"auto={auto}\nexit={'true' if exit_after else 'false'}\ndelay=100\nout=\njei.data=false\n", encoding="utf-8")
    (mc / "packforge").mkdir(exist_ok=True)
    print(f"✓ installed {j.name} into {mc / 'mods'}\n"
          f"Next: start the instance, create a throwaway single-player world and wait until you are in it"
          f"{' (the game quits by itself when the capture is done)' if exit_after else '; the game stays open and says \"Capture done\" in chat'}.\n"
          f"Then: make mod-collect PACK={pack}")
    return 0


def collect(pack: str) -> int:
    mc = mc_dir(pack)
    if mc is None:
        return 1
    files = sorted((mc / "packforge").glob("*.json"))
    if not files:
        print("✗ nothing in the instance's packforge folder yet. Join a world with the mod installed first.", file=sys.stderr)
        return 1
    dest = ROOT / "workspace" / pack / "capture" / "mod"
    dest.mkdir(parents=True, exist_ok=True)
    for f in files:
        shutil.copyfile(f, dest / f.name)
        print(f"✓ {dest / f.name}")
    log = mc / "logs" / "latest.log"
    if log.is_file():
        shutil.copyfile(log, dest / "latest.log")
        print(f"✓ {dest / 'latest.log'}")
    snaps = mc / "packforge" / "snapshots"
    if snaps.is_dir():
        shutil.copytree(snaps, dest / "snapshots", dirs_exist_ok=True)
        print(f"✓ {dest / 'snapshots'}")
    return 0


def remove(pack: str) -> int:
    mc = mc_dir(pack)
    if mc is None:
        return 1
    n = 0
    for f in list((mc / "mods").glob(JAR_GLOB)) + [mc / "config" / "packforge.properties"]:
        if f.exists():
            f.unlink(); n += 1
    print(f"✓ removed {n} file(s) from {mc}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    for name in ("install", "collect", "remove"):
        sp = sub.add_parser(name)
        sp.add_argument("--pack", default="liminal")
        if name == "install":
            sp.add_argument("--auto", default="jei,keybindings")
            sp.add_argument("--exit", action="store_true", dest="exit_after")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        return build()
    if a.cmd == "install":
        return install(a.pack, a.auto, a.exit_after)
    return collect(a.pack) if a.cmd == "collect" else remove(a.pack)


if __name__ == "__main__":
    raise SystemExit(main())
