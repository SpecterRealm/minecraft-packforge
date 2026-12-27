"""Look mods up in our own list. find, with, paste and gaps only read files on this machine.

  python3 -m modlist find <text>            what we know about a mod
  python3 -m modlist with <mod> [<mod> ...] mods that work with all of these
  python3 -m modlist paste [--builds-on <mod>]  add every mod linked in the page you just copied
  python3 -m modlist github <mod>           find projects on GitHub that name this mod (needs gh, signed in)
  python3 -m modlist gaps                   mods in our packs with no link besides CurseForge
  python3 -m modlist update --packs-dir <packs folder> --jars <mods folder> [<mods folder> ...] [--modrinth]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import modlist
from library import modrinth
from modlist import sources

PACKS = ["verdant", "elysian", "influx", "liminal"]
HOW = {"needs": "needs it", "supports": "optional support", "recipes": "has recipes or data for it"}


def _have(repo: dict, jars: dict) -> bool:
    """The project is a mod we already read from its own file."""
    return any(r.get("urls", {}).get("github", "").lower() == repo["url"].lower() for r in jars.values())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="modlist", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("find").add_argument("text")
    sub.add_parser("with").add_argument("mods", nargs="+")
    u = sub.add_parser("update")
    u.add_argument("--packs-dir", type=Path)
    u.add_argument("--packs", nargs="+", default=PACKS)
    u.add_argument("--jars", type=Path, nargs="+", default=[])
    u.add_argument("--modrinth", action="store_true", help="ask Modrinth for the page of each new file (by its checksum)")
    p = sub.add_parser("paste")
    p.add_argument("--builds-on", help="the mod whose related-mods page this is, by its CurseForge slug")
    p.add_argument("--file", type=Path, help="read a saved page instead of what was copied")
    sub.add_parser("github").add_argument("mod")
    sub.add_parser("gaps")
    a = ap.parse_args(argv)
    mods, jars, repos = modlist.load(), modlist.load(modlist.JARS, "id"), modlist.load(modlist.GITHUB, "id")
    if a.cmd == "paste":
        page = a.file.read_text(encoding="utf-8", errors="replace") if a.file else sources.clipboard()
        seen = len(sources.page_mods(page))
        if not seen:
            print("no mod links in what was copied: select the whole page in the browser, copy it, then run this again", file=sys.stderr)
            return 1
        new = modlist.add_page(mods, page, a.builds_on)
        modlist.save(mods)
        for r in new:
            print(f"new: {r.get('name') or r['slug']}  {next(iter(r['urls'].values()))}")
        print(f"{seen} mods in the page, {len(new)} new, {len(mods)} known in all")
        return 0
    if a.cmd == "gaps":
        gaps = modlist.only_curseforge(modlist.public(mods))
        print("\n".join(gaps))
        print(f"{len(gaps)} of the {len(modlist.public(mods))} mods in our packs have no link besides CurseForge")
        return 0
    if a.cmd == "find":
        rows = modlist.find(mods, a.text)
        for r in rows:
            print(json.dumps(r, ensure_ascii=False))
        return 0 if rows else 1
    if a.cmd == "with":
        try:
            ids = [modlist.resolve(jars, mods, m) for m in a.mods]
        except LookupError as e:
            print(e, file=sys.stderr)
            return 1
        rows = modlist.works_with(jars, ids) + modlist.works_with({k: r for k, r in repos.items() if not _have(r, jars)}, ids)
        for r in rows:
            print(f"{r['name']} ({r['id']}{', GitHub' if '/' in r['id'] else ''}): " + "; ".join(f"{i}: {', '.join(HOW[k] for k in ks)}" for i, ks in r["how"].items()))
        print(f"{len(rows)} work with {' and '.join(ids)}, out of {len(jars)} mods on this machine and {len(repos)} projects found on GitHub")
        return 0
    if a.cmd == "github":
        try:
            mod = modlist.resolve(jars, mods, a.mod)
        except LookupError:
            mod = a.mod
        try:
            new = sources.github(repos, mod)
        finally:
            modlist.save(repos, modlist.GITHUB)
        print(f"{new} new projects, {sum(mod in r.get(k, []) for r in repos.values() for k in ('needs', 'supports'))} name {mod}, {len(repos)} known in all")
        return 0
    if a.packs_dir:
        modlist.add_packs(mods, a.packs_dir, a.packs)
    new = modlist.add_jars(jars, a.jars)
    files = {p.name: p for d in a.jars for p in Path(d).glob("*.jar")}
    asked = {r["jar"]: files[r["jar"]] for r in mods.values() if r.get("jar") in files and "modrinth" not in r.get("urls", {})} if a.modrinth else {}
    modlist.add_links(mods, jars, modrinth.describe(asked) if asked else {})
    modlist.save(jars, modlist.JARS)
    modlist.save(mods)
    if a.packs_dir:
        modlist.save(modlist.public(mods), modlist.PUBLIC)
    print(f"{len(mods)} mods known, {len(modlist.public(mods))} in our packs, {len(jars)} read from files ({new} new files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
