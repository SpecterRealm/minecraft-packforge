"""python3 -m mcmeta fetch   refresh Minecraft releases and which loaders support each (metadata only)."""
import sys
from pathlib import Path

from . import fetch

ROOT = Path(__file__).resolve().parent.parent / "workspace" / "library" / "minecraft.json"

if __name__ == "__main__":
    if sys.argv[1:] != ["fetch"]:
        raise SystemExit(__doc__)
    d = fetch(ROOT)
    print(f"✓ {len(d['releases'])} releases; " + ", ".join(f"{k} {len(v)}" for k, v in d["loaders"].items()))
