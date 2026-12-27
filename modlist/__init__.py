"""Every mod we know about, in two parts.

Public, in the repository: modlist/mods.jsonl, the mods our packs run, with a name and a link each and nothing else.
Private, in workspace/modlist/ (git ignores it): details.jsonl, every mod we have come across and our own notes on it,
jars.jsonl, what each mod file on this machine says it needs, supports and ships recipes for, and github.jsonl, the same
for projects found on GitHub.

Links are labelled by site. CurseForge is one of them, never the only one we want. Do not save CurseForge API data in either part: its terms forbid saving it, public or not."""
from __future__ import annotations

import json
import tomllib
from pathlib import Path

from library import scan
from modlist import sources

HERE = Path(__file__).parent
PUBLIC = HERE / "mods.jsonl"
PRIVATE = HERE.parent / "workspace" / "modlist"
DETAILS = PRIVATE / "details.jsonl"
JARS = PRIVATE / "jars.jsonl"
GITHUB = PRIVATE / "github.jsonl"
CF = "https://www.curseforge.com/minecraft/mc-mods/"
PUBLIC_FIELDS = ("slug", "name", "urls")
SETS = ("packs", "was_in", "builds_on", "found_in")
LINKS = ("needs", "supports", "recipes")
_ORDER = ("slug", "id", "name", "packs", "was_in", "builds_on", "urls")


def load(path: Path = DETAILS, key: str = "slug") -> dict[str, dict]:
    if not Path(path).exists():
        return {}
    return {r[key]: r for r in (json.loads(x) for x in Path(path).read_text(encoding="utf-8").split("\n") if x.strip())}


def save(rows: dict[str, dict], path: Path = DETAILS) -> None:
    lines = []
    for k in sorted(rows):
        row = rows[k]
        order = [f for f in _ORDER if f in row] + sorted(set(row) - set(_ORDER))
        lines.append(json.dumps({f: row[f] for f in order}, ensure_ascii=False))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def public(mods: dict[str, dict]) -> dict[str, dict]:
    """The mods our packs run, with only a name and a link."""
    return {s: {k: r[k] for k in PUBLIC_FIELDS if k in r} for s, r in mods.items() if r.get("packs")}


def merge(mods: dict[str, dict], slug: str, **fields) -> dict:
    """Add what is new about a mod. Lists are joined and empty values never remove what is known."""
    row = mods.setdefault(slug, {"slug": slug})
    for k, v in fields.items():
        if k in SETS:
            both = sorted(set(row.get(k, [])) | set(v or []))
            if both:
                row[k] = both
        elif k == "urls":
            if v:
                row[k] = dict(sorted({**row.get(k, {}), **v}.items()))
        elif v not in (None, ""):
            row[k] = v
    return row


def add_packs(mods: dict[str, dict], packs_dir: Path, names: list[str]) -> None:
    """Read each pack's packwiz files. Which packs a mod is in is replaced for these packs, so a dropped mod
    stays listed, with the pack under was_in."""
    for name in names:
        files = sorted((Path(packs_dir) / name / "mods").glob("*.pw.toml"))
        if not files:
            raise FileNotFoundError(f"no mod files for pack {name} in {packs_dir}")
        for row in mods.values():
            if name in row.get("packs", []):
                row["packs"] = [p for p in row["packs"] if p != name]
                merge(mods, row["slug"], was_in=[name])
        for f in files:
            d = tomllib.loads(f.read_text(encoding="utf-8"))
            slug = f.name.removesuffix(".pw.toml")
            source = d.get("update", {})
            urls = {"curseforge": CF + slug} if "curseforge" in source else {}
            if "modrinth" in source and "modrinth" not in mods.get(slug, {}).get("urls", {}):
                urls["modrinth"] = f"https://modrinth.com/mod/{source['modrinth']['mod-id']}"
            merge(mods, slug, name=d.get("name"), packs=[name], urls=urls, jar=d.get("filename"))
    for row in mods.values():
        gone = [p for p in row.get("was_in", []) if p not in row.get("packs", [])]
        for k, v in (("packs", row.get("packs")), ("was_in", gone)):
            if v:
                row[k] = v
            else:
                row.pop(k, None)


def add_jars(jars: dict[str, dict], folders: list[Path]) -> int:
    """Read the mod files in these folders and return how many were new. A file already read is skipped by its name."""
    seen = {j for r in jars.values() for j in r["jars"]}
    new = 0
    for path in sorted({p.name: p for d in folders for p in Path(d).glob("*.jar")}.values()):
        if path.name in seen:
            continue
        new += 1
        for r in scan.scan_jar(path):
            if r.get("bundled_in"):
                continue
            row = jars.setdefault(r["id"], {"id": r["id"], "name": r["name"], "jars": []})
            row["jars"] = sorted({*row["jars"], path.name})
            kinds = {"required": "needs", "optional": "supports", "incompatible": "clashes", "discouraged": "clashes"}
            found = {k: set() for k in ("needs", "supports", "clashes")}
            for link in r.get("links", {}).values():
                if got := sources.label(str(link)):
                    row.setdefault("urls", {}).setdefault(*got)
            for d in r["deps"]:
                if d["id"] and d["id"] != r["id"]:
                    found[kinds.get(d["type"], "supports")].add(d["id"])
            for k, v in (*found.items(), ("recipes", r.get("works_with", {}))):
                both = sorted(set(row.get(k, [])) | set(v))
                if both:
                    row[k] = both
    return new


def add_links(mods: dict[str, dict], jars: dict[str, dict], modrinth: dict[str, dict] | None = None) -> None:
    """Give each known mod the links found inside its file, and its Modrinth page and source ({file name: {url, source}})."""
    by_jar: dict[str, dict] = {}
    for r in jars.values():
        for j in r["jars"]:
            by_jar[j] = {**r.get("urls", {}), **by_jar.get(j, {})}
    for row in mods.values():
        found = dict(by_jar.get(row.get("jar"), {}))
        hit = (modrinth or {}).get(row.get("jar"), {})
        for link in (hit.get("source"), hit.get("url")):
            if link and (got := sources.label(link)):
                found[got[0]] = got[1]
        merge(mods, row["slug"], urls={k: v for k, v in found.items() if k != "curseforge" or k not in row.get("urls", {})})


def only_curseforge(mods: dict[str, dict]) -> list[str]:
    """Mods we know no other home for."""
    return sorted(s for s, r in mods.items() if not set(r.get("urls", {})) - {"curseforge"})


def add_page(mods: dict[str, dict], page: str, builds_on: str | None = None) -> list[dict]:
    """Add the mods linked in a copied page. Returns the ones that were not known."""
    new = []
    for slug, m in sources.page_mods(page).items():
        if slug == builds_on:
            continue
        fresh = slug not in mods
        row = merge(mods, slug, name=mods.get(slug, {}).get("name") or m["name"], urls={m["site"]: m["url"]}, found_in=["pasted links"],
                    builds_on=[builds_on] if builds_on else [])
        if fresh:
            new.append(row)
    return sorted(new, key=lambda r: r["slug"])


def resolve(jars: dict[str, dict], mods: dict[str, dict], text: str) -> str:
    """The mod id for an id, a name or a CurseForge slug. Raises LookupError when nothing here mentions it."""
    t = text.lower().strip()
    if t in jars:
        return t
    jar = mods.get(t, {}).get("jar")
    hits = sorted(i for i, r in jars.items() if r["name"].lower() == t or (jar and jar in r["jars"]))
    if len(hits) > 1:
        raise LookupError(f"{text} could be {', '.join(hits)}: use one of those")
    if hits:
        return hits[0]
    for guess in (t, t.replace("-", "_").replace(" ", "_"), t.replace("-", "").replace(" ", "")):
        if guess in jars or any(guess in r.get(k, []) for r in jars.values() for k in LINKS):
            return guess
    raise LookupError(f"no mod file here is, or mentions, {text}")


def works_with(jars: dict[str, dict], ids: list[str]) -> list[dict]:
    """Mods that link to every one of these mods, and how: they need it, support it, or ship recipes or data for it."""
    out = []
    for r in jars.values():
        how = {i: [k for k in LINKS if i in r.get(k, [])] for i in ids}
        if r["id"] not in ids and all(how.values()):
            out.append({"id": r["id"], "name": r["name"], "how": how})
    return sorted(out, key=lambda r: r["name"].lower())


def find(mods: dict[str, dict], text: str) -> list[dict]:
    """Mods whose slug, name or base mod contains the text."""
    t = text.lower()
    return [r for r in mods.values() if any(t in str(r.get(k, "")).lower() for k in ("slug", "name", "builds_on"))]
