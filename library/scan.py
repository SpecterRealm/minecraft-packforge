"""Fill the mod library from the jars and config files alone, no game needed.

For each mod, per version: name, authors, license, description, links from its metadata; what it requires and what it
can work with; what its data adds (recipe types and counts, its own data folders, and data it carries for other mods,
which is how two mods "join"); and every setting in its config files with the default and allowed range."""
from __future__ import annotations

import io
import json
import re
import tomllib
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path

from . import load, _path

PLATFORM = {"minecraft", "neoforge", "forge", "java", "c"}
_DATA = re.compile(r"^data/([a-z0-9_.-]+)/([a-z0-9_./-]+)\.json$")


LOADERS = {"META-INF/neoforge.mods.toml": "NeoForge", "META-INF/mods.toml": "Forge"}


def _toml(z: zipfile.ZipFile) -> dict:
    for name, loader in LOADERS.items():
        if name in z.namelist():
            try:
                return {**tomllib.loads(z.read(name).decode("utf-8", "replace")), "_loader": loader}
            except tomllib.TOMLDecodeError:
                return {}
    return {}


def _data(z: zipfile.ZipFile, own: set[str]) -> dict:
    """Recipe types with counts, data folders the mod defines, and other mods it carries data or conditional recipes for."""
    types: Counter = Counter()
    folders: Counter = Counter()
    compat: dict[str, set] = {}
    for n in z.namelist():
        m = _DATA.match(n)
        if not m:
            continue
        ns, rest = m.groups()
        kind = rest.split("/")[0]
        if ns not in own and ns not in PLATFORM:
            compat.setdefault(ns, set()).add(kind)             # files for another mod: data/<other>/...
        try:
            j = json.loads(z.read(n).decode("utf-8", "replace"))
        except (ValueError, KeyError):
            continue
        if not isinstance(j, dict):
            continue
        if kind == "recipe" and isinstance(j.get("type"), str):
            types[j["type"]] += 1
        elif ns in own and kind not in ("recipe", "recipes", "loot_table", "loot_tables", "tags", "advancement", "advancements", "worldgen"):
            folders[kind] += 1                                # its own data-driven content, e.g. generator_types
        for c in j.get("neoforge:conditions", []) or j.get("conditions", []) or []:
            if isinstance(c, dict) and c.get("type", "").endswith("mod_loaded") and c.get("modid") not in own | PLATFORM:
                compat.setdefault(c["modid"], set()).add("only when loaded: " + kind)
        for s in re.findall(r'"(?:item|tag|id|Name|block|fluid)"\s*:\s*"#?([a-z0-9_.-]+):', json.dumps(j)):
            if s not in own and s not in PLATFORM and kind == "recipe" and ns in own:
                compat.setdefault(s, set()).add("uses its items")
    return {"recipe_types": dict(types.most_common()), "data_folders": dict(folders),
            "works_with": {k: sorted(v) for k, v in sorted(compat.items())}}


def scan_jar(path: Path) -> list[dict]:
    """One record per mod the jar declares (bundled jars inside it too)."""
    try:
        z = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile):
        return []
    out = []
    with z:
        meta = _toml(z)
        mods = [m for m in meta.get("mods", []) if m.get("modId")]
        own = {m["modId"] for m in mods}
        data = _data(z, own) if mods else {}
        table = meta.get("dependencies", {})
        for m in mods:
            mid = m["modId"]
            raw = table if isinstance(table, list) else (table.get(mid, []) if isinstance(table, dict) else [])
            deps = [{"id": d.get("modId", ""), "type": str(d.get("type") or ("required" if d.get("mandatory", True) else "optional")).lower(),
                     "versions": d.get("versionRange", ""), "side": str(d.get("side", "BOTH")).upper()}
                    for d in raw if isinstance(d, dict) and d.get("modId") not in PLATFORM]
            mc = next((d.get("versionRange", "") for d in raw if isinstance(d, dict) and d.get("modId") == "minecraft"), "")
            logo = m.get("logoFile") or meta.get("logoFile") or ""
            links = {k: v for k, v in (("issues", meta.get("issueTrackerURL") or m.get("issueTrackerURL")), ("home", m.get("displayURL"))) if v}
            out.append({"id": mid, "version": str(m.get("version", "")), "name": m.get("displayName", mid), "authors": m.get("authors", ""),
                        "license": meta.get("license", ""), "description": " ".join(str(m.get("description", "")).split())[:600],
                        "links": links, "deps": deps, "jar": Path(path).name, "loader": meta.get("_loader", ""), "mc": mc,
                        "logo_file": logo if logo in z.namelist() else "", "jar_path": str(path), **data})
        for n in z.namelist():
            if n.startswith("META-INF/jarjar/") and n.endswith(".jar"):
                try:
                    inner = zipfile.ZipFile(io.BytesIO(z.read(n)))
                except zipfile.BadZipFile:
                    continue
                meta2 = _toml(inner)
                for m in meta2.get("mods", []):
                    if m.get("modId"):
                        out.append({"id": m["modId"], "version": str(m.get("version", "")), "name": m.get("displayName", m["modId"]),
                                    "license": meta2.get("license", ""), "bundled_in": Path(path).name, "deps": [], "jar": Path(path).name})
    return out


def config_options(text: str) -> list[dict]:
    """Settings in a NeoForge .toml config, with the comment, default and range written above each."""
    out, notes, section = [], [], ""
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("#"):
            notes.append(s.lstrip("#").strip())
        elif s.startswith("["):
            section, notes = s.strip("[]").strip(), []
        elif "=" in s:
            key, _, val = s.partition("=")
            o = {"key": (section + "." if section else "") + key.strip(), "value": val.strip()}
            for n in notes:
                if n.lower().startswith("default:"):
                    o["default"] = n.split(":", 1)[1].strip()
                elif n.lower().startswith(("range:", "allowed values:")):
                    o["range"] = n.split(":", 1)[1].strip()
                elif n:
                    o["comment"] = (o.get("comment", "") + " " + n.lstrip(". ")).strip()
            out.append(o)
            notes = []
    return out


def configs_for(mod: str, config_dir: Path) -> list[dict]:
    """Config files named after the mod (mod.toml, mod-common.toml, mod/...) and their settings."""
    out = []
    if not config_dir or not Path(config_dir).is_dir():
        return out
    for p in sorted(Path(config_dir).rglob("*.toml")):
        rel = p.relative_to(config_dir).as_posix()
        stem = rel.split("/")[0].removesuffix(".toml")
        if stem == mod or stem.startswith(mod + "-") or stem.startswith(mod + "_"):
            try:
                out.append({"file": "config/" + rel, "options": config_options(p.read_text(encoding="utf-8", errors="replace"))})
            except OSError:
                pass
    return out


def scan_pack(mc_dir: Path) -> dict[str, dict]:
    """{mod id: record} for every jar in a pack's mods folder, with its config settings."""
    out: dict[str, dict] = {}
    for jar in sorted((Path(mc_dir) / "mods").glob("*.jar")):
        for r in scan_jar(jar):
            if r["id"] not in out:
                r["configs"] = configs_for(r["id"], Path(mc_dir) / "config")
                out[r["id"]] = r
    for r in out.values():                                     # add-ons: mods that require this one
        r["addons"] = sorted(o["id"] for o in out.values() if any(d["id"] == r["id"] and d["type"] == "required" for d in o.get("deps", [])))
    return out


def record(root: Path, rec: dict, pack: str) -> dict:
    """Store one scan under the mod's library record, per version; hand-written fields are kept."""
    d = load(root, rec["id"])
    d.setdefault("name", rec.get("name"))
    if rec.get("license") and not d.get("license"):
        d["license"] = rec["license"]
    if rec.get("description") and not d.get("summary"):
        d["summary"] = rec["description"]
    for k, v in rec.get("links", {}).items():
        if k == "issues":
            d["links"].setdefault("issues", v)
    vers = d.setdefault("versions", {})
    old = vers.get(rec["version"], {})
    packs = sorted(set(old.get("packs", [])) | {pack})
    vers[rec["version"]] = {**{k: v for k, v in rec.items() if k not in ("id", "version", "jar_path", "logo_file")}, "packs": packs,
                            "scanned": date.today().isoformat()}
    if not rec.get("configs") and old.get("configs"):               # a jar-only read has no config files: keep what a run found
        vers[rec["version"]]["configs"] = old["configs"]
    if rec.get("logo_file") and rec.get("jar_path"):               # the mod's own logo, from its jar
        try:
            with zipfile.ZipFile(rec["jar_path"]) as z:
                (Path(root) / "logos").mkdir(parents=True, exist_ok=True)
                (Path(root) / "logos" / f"{rec['id']}.png").write_bytes(z.read(rec["logo_file"]))
        except (OSError, KeyError, zipfile.BadZipFile):
            pass
    d["latest"] = rec["version"]
    p = _path(root, rec["id"])
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, indent=1, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    return d
