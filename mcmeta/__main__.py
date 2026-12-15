"""python3 -m mcmeta fetch                     refresh Minecraft releases and which loaders support each (metadata only)
python3 -m mcmeta notes                     Mojang's patch notes for every release
python3 -m mcmeta registries [--since 1.20] [--java PATH] [--docker]
                                            download each release's server jar, export its registries, delete the jar;
                                            releases needing a newer Java than this machine has run in a Docker container
                                            (eclipse-temurin), so no Java is installed here; --docker runs them all there"""
import argparse
import json
from pathlib import Path

from . import DOCKER_JAVA, _vkey_mc, export_registries, java_needed, fetch, fetch_notes, load

LIB = Path(__file__).resolve().parent.parent / "workspace" / "library"


def main() -> int:
    ap = argparse.ArgumentParser(prog="python3 -m mcmeta", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["fetch", "notes", "registries"])
    ap.add_argument("--since", default="1.20")
    ap.add_argument("--java")
    ap.add_argument("--docker", action="store_true")
    a = ap.parse_args()
    if a.cmd == "fetch":
        d = fetch(LIB / "minecraft.json")
        print(f"✓ {len(d['releases'])} releases; " + ", ".join(f"{k} {len(v)}" for k, v in d["loaders"].items()))
    elif a.cmd == "notes":
        print(f"✓ {fetch_notes(LIB / 'minecraft' / 'notes')} new patch notes")
    else:
        import subprocess
        from headless.__main__ import find_java
        try:
            java = find_java(a.java)
            jv = int(subprocess.run([java, "-version"], capture_output=True, text=True).stderr.split('"')[1].split(".")[0])
        except SystemExit:
            java, jv = "", 0
        all_rels = [r["mc"] for r in load(LIB / "minecraft.json").get("releases", [])]
        rels = [m for m in all_rels if _vkey_mc(m) >= _vkey_mc(a.since)]
        older = [m for m in all_rels if _vkey_mc(m) < _vkey_mc(a.since)]
        rels += older[:1]                             # the release before, so the first one has something to compare with
        out = LIB / "minecraft" / "registries"
        for mc in sorted(rels, key=_vkey_mc):
            if (out / f"{mc}.json").exists():
                continue
            need = java_needed(mc)
            use = java if (java and jv >= need and not a.docker) else "docker:" + DOCKER_JAVA[max(need, 21)]
            try:
                f = export_registries(mc, use, out, LIB / "minecraft" / "work")
                print(f"✓ {mc}{' (docker)' if use.startswith('docker:') else ''}: {sum(len(v) for v in json.loads(f.read_text()).values())} entries")
            except Exception as e:                    # one bad release should not stop the rest
                print(f"✗ {mc}: {e}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
