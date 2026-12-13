"""Extract item textures from mod JARs into <out-dir>/<mod>/<item>.png.

For each mod JAR, pulls assets/<mod>/textures/item/*.png first,
then assets/<mod>/textures/block/*.png as a fallback for items that
share their texture with their block form. When both exist, item wins.

Vanilla textures come from the Minecraft client extra JAR, not a mod JAR.
Pass --minecraft-jar to include it.

Usage:
    python3 extract_textures.py \\
        --mods-dir ~/Library/Application\\ Support/PrismLauncher/instances/CP-Liminal-Dev/minecraft/mods \\
        --out-dir packs/liminal/capture/textures \\
        [--minecraft-jar "~/Library/Application Support/PrismLauncher/libraries/net/minecraft/client/<ver>/client-<ver>-extra.jar"]
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path


def _find_mc_extra_jar(prism_data: Path | None = None) -> Path | None:
    """Auto-detect the Minecraft client extra JAR from the Prism library cache."""
    base = prism_data or (Path.home() / "Library" / "Application Support" / "PrismLauncher")
    client_dir = base / "libraries" / "net" / "minecraft" / "client"
    if not client_dir.is_dir():
        return None
    candidates = sorted(client_dir.rglob("*-extra.jar"), reverse=True)
    return candidates[0] if candidates else None


def extract(mods_dir: Path, out_dir: Path, minecraft_jar: Path | None = None,
            verbose: bool = False) -> int:
    jars = sorted(mods_dir.glob("*.jar"))
    if not jars:
        print(f"No .jar files found in {mods_dir}", file=sys.stderr)
        return 1

    # Prepend Minecraft vanilla JAR so mod textures override vanilla
    mc_jar = minecraft_jar or _find_mc_extra_jar()
    all_jars = ([mc_jar] if mc_jar else []) + jars
    if mc_jar:
        print(f"Minecraft JAR: {mc_jar.name}")
    else:
        print("No Minecraft client JAR found — vanilla textures will be missing (pass --minecraft-jar)")
    print(f"Scanning {len(all_jars)} JARs …", flush=True)

    # Two-pass: item textures first, block textures as fallback.
    # Pass 1 collects all item textures.
    # Pass 2 adds block textures only where no item texture exists.
    item_written: set[tuple[str, str]] = set()  # (mod, name)
    block_pass: list[tuple[str, str, bytes]] = []  # (mod, name, data)

    out_dir.mkdir(parents=True, exist_ok=True)
    item_count = 0
    block_count = 0

    for jar_path in all_jars:
        try:
            with zipfile.ZipFile(jar_path) as zf:
                names = zf.namelist()
                for entry in names:
                    parts = entry.split("/")
                    # assets/<mod>/textures/item/<name>.png
                    # assets/<mod>/textures/block/<name>.png
                    if (len(parts) != 5
                            or parts[0] != "assets"
                            or parts[2] != "textures"
                            or parts[3] not in ("item", "block")
                            or not parts[4].endswith(".png")):
                        continue
                    mod = parts[1]
                    name = parts[4][:-4]  # strip .png
                    kind = parts[3]
                    try:
                        data = zf.read(entry)
                    except Exception:
                        continue
                    if kind == "item":
                        dest = out_dir / mod / (name + ".png")
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(data)
                        item_written.add((mod, name))
                        item_count += 1
                    else:
                        block_pass.append((mod, name, data))
        except zipfile.BadZipFile:
            if verbose:
                print(f"  skip (bad zip): {jar_path.name}", file=sys.stderr)
        except Exception as e:
            if verbose:
                print(f"  skip {jar_path.name}: {e}", file=sys.stderr)

    # Pass 2: block textures where no item texture exists yet
    for mod, name, data in block_pass:
        if (mod, name) not in item_written:
            dest = out_dir / mod / (name + ".png")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            block_count += 1

    total = item_count + block_count
    print(f"Done: {item_count} item + {block_count} block-fallback = {total} textures → {out_dir}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mods-dir", required=True, metavar="PATH",
                    help="Prism instance mods folder (…/instances/<name>/minecraft/mods)")
    ap.add_argument("--out-dir", required=True, metavar="PATH",
                    help="Output folder for textures (e.g. packs/liminal/capture/textures)")
    ap.add_argument("--minecraft-jar", metavar="PATH",
                    help="Minecraft client extra JAR (auto-detected from Prism if omitted)")
    ap.add_argument("--verbose", "-v", action="store_true")
    a = ap.parse_args(argv)
    mc_jar = Path(a.minecraft_jar).expanduser().resolve() if a.minecraft_jar else None
    return extract(Path(a.mods_dir).expanduser().resolve(),
                   Path(a.out_dir).expanduser().resolve(),
                   mc_jar,
                   a.verbose)


if __name__ == "__main__":
    sys.exit(main())
