#!/usr/bin/env python3
"""In-instance capture: run the exporter inside a Prism instance's own single-player world, no Docker.

  instance.py install --instance MC_DIR
  instance.py finish  --instance MC_DIR --pack DIR --capture DIR

MC_DIR is the instance's game folder (Prism: instances/<name>/minecraft). `install` copies the same KubeJS exporter
the Docker run uses into MC_DIR/kubejs/server_scripts/; the person then opens a throwaway world, and the integrated
server writes the dump. `finish` builds the schema 3 snapshot with capture.py's own finalize and rotation
(meta.capture_method "instance"), then removes the exporter from the instance.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import capture  # noqa: E402

EXPORTER = HERE / "export" / "zz_lab_export.js"
METHOD = "instance"


def exporter_path(mc_dir: Path) -> Path:
    return mc_dir / "kubejs" / "server_scripts" / EXPORTER.name


def raw_path(mc_dir: Path) -> Path:
    return mc_dir / "kubejs" / "lab_export" / "raw.json"


def require_instance(mc_dir: Path) -> bool:
    if mc_dir.is_dir():
        return True
    print(f"✗ instance game folder not found: {mc_dir}\n"
          f"  Create and install the dev instance first (make PACK={_pack()} dev), or set LAB_INSTANCE to its "
          "minecraft folder.", file=sys.stderr)
    return False


def _pack() -> str:
    """The pack the make target runs for: make runs this tool inside packs/<pack>."""
    here = Path.cwd()
    return here.name if here.parent.name == "packs" else "<pack>"


def install(mc_dir: Path) -> int:
    if not require_instance(mc_dir):
        return 1
    target = exporter_path(mc_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(EXPORTER, target)
    # A dump left by an earlier run would be finalized as if this run wrote it.
    raw_path(mc_dir).unlink(missing_ok=True)
    print(f"✓ exporter installed: {target}\n"
          "Next:\n"
          "  1. Start the dev instance in Prism (it must already have the pack installed, with KubeJS).\n"
          "  2. Create a new single-player world (any type; throw it away afterwards) and wait until you are in it.\n"
          "     The exporter runs as the world loads; the KubeJS log (logs/kubejs/server.log) ends with "
          "'[LABDUMP] done'.\n"
          "  3. Save and Quit to Title (or quit the game).\n"
          f"  4. Run: make capture-finish PACK={_pack()}")
    return 0


def finish(mc_dir: Path, pack: Path, capture_dir: Path) -> int:
    if not require_instance(mc_dir):
        return 1
    exporter = exporter_path(mc_dir)
    if not exporter.is_file():
        print(f"✗ the exporter is not installed in {mc_dir}, so there is no new dump to finish.\n"
              f"  Run make capture-install PACK={_pack()} first.", file=sys.stderr)
        return 1
    installed_at = exporter.stat().st_mtime
    # The KubeJS server log is only rewritten when a world opens, so an older one can hold a past run's done line.
    logs = [str(p) for p in (mc_dir / "logs" / "kubejs" / "server.log", mc_dir / "logs" / "latest.log")
            if p.is_file() and p.stat().st_mtime >= installed_at]
    rc = capture.finalize(pack, capture_dir, raw_path(mc_dir), logs, baseline=False, kubejs_off=False,
                          file_method=METHOD)
    if rc != 0:
        print("✗ no finished dump in the instance; the exporter is still installed.\n"
              "  Open a single-player world in the instance, wait for '[LABDUMP] done' in logs/kubejs/server.log, "
              f"quit, then run make capture-finish PACK={_pack()} again.", file=sys.stderr)
        return rc
    exporter.unlink(missing_ok=True)
    print(f"✓ exporter removed from {mc_dir}\n"
          "Next: delete the throwaway world in the game if you like, then compare with "
          f"make PACK={_pack()} diff-current-vs-previous.")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("install")
    i.add_argument("--instance", required=True, help="the instance's minecraft folder")
    f = sub.add_parser("finish")
    f.add_argument("--instance", required=True, help="the instance's minecraft folder")
    f.add_argument("--pack", required=True)
    f.add_argument("--capture", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "install":
        return install(Path(a.instance))
    return finish(Path(a.instance), Path(a.pack), Path(a.capture))


if __name__ == "__main__":
    sys.exit(main())
