"""Mod jars on disk: which mod ids each holds and what it needs, and the set of jars a chosen list of mods requires."""
from __future__ import annotations

import io
import tomllib
import zipfile
from pathlib import Path

PLATFORM = {"minecraft", "neoforge", "forge", "java"}


def read_jar(path: Path) -> list[dict]:
    """The mods a jar declares, and the ones bundled inside it (jar-in-jar): [{id, version, jar, deps: [{id, required, side}]}].
    A jar that is not a NeoForge mod gives []."""
    try:
        with zipfile.ZipFile(path) as z:
            out = _declared(z, path)
            for n in z.namelist():
                if n.startswith("META-INF/jarjar/") and n.endswith(".jar"):
                    try:
                        with zipfile.ZipFile(io.BytesIO(z.read(n))) as inner:
                            out += _declared(inner, path)
                    except (zipfile.BadZipFile, KeyError):
                        pass
            return out
    except (OSError, zipfile.BadZipFile):
        return []


def _declared(z: zipfile.ZipFile, path: Path) -> list[dict]:
    name = next((n for n in ("META-INF/neoforge.mods.toml", "META-INF/mods.toml") if n in z.namelist()), None)
    if not name:
        return []
    try:
        data = tomllib.loads(z.read(name).decode("utf-8", "replace"))
    except (tomllib.TOMLDecodeError, KeyError):
        return []
    out = []
    for m in data.get("mods", []):
        mid = m.get("modId")
        if not mid:
            continue
        deps = []
        table = data.get("dependencies", {})
        raw = table if isinstance(table, list) else (table.get(mid, []) if isinstance(table, dict) else [])   # some jars write a bare list
        for d in raw:
            if not isinstance(d, dict):
                continue
            kind = str(d.get("type") or ("required" if d.get("mandatory", True) else "optional")).lower()
            deps.append({"id": d.get("modId", ""), "required": kind == "required", "side": str(d.get("side", "BOTH")).upper()})
        out.append({"id": mid, "version": str(m.get("version", "")), "jar": str(path), "deps": deps})
    return out


def index(mods_dir: Path) -> dict[str, dict]:
    """{mod id: info} for every jar in a mods folder (the first jar wins when two declare the same id)."""
    idx: dict[str, dict] = {}
    for jar in sorted(Path(mods_dir).glob("*.jar")):
        for m in read_jar(jar):
            idx.setdefault(m["id"], m)
    return idx


def closure(wanted: list[str], idx: dict[str, dict], side: str = "SERVER") -> tuple[list[str], list[str], list[str]]:
    """(jars, mod ids included, missing ids): the jars needed to load ``wanted`` and what they require, other mods only.
    Dependencies marked for the other side are skipped. Anything required but not in ``idx`` (and not the platform) is missing."""
    other = "CLIENT" if side == "SERVER" else "SERVER"
    have: dict[str, None] = {}
    missing: dict[str, None] = {}
    todo = list(wanted)
    while todo:
        mid = todo.pop()
        if mid in have or mid in PLATFORM:
            continue
        info = idx.get(mid)
        if info is None:
            missing[mid] = None
            continue
        have[mid] = None
        for d in info["deps"]:
            if d["required"] and d["side"] != other and d["id"] not in PLATFORM and d["id"] not in have:
                todo.append(d["id"])
    jars = sorted({idx[m]["jar"] for m in have})
    return jars, sorted(have), sorted(m for m in missing if m not in wanted or m not in idx)


_CLASS_CACHE: dict = {}


def mod_with_class(idx: dict, cls: str) -> str | None:
    """The mod whose jar holds this class (a dotted name), or None. Reads each jar's entry list once."""
    entry = cls.split("$")[0].replace(".", "/") + ".class"
    if entry.startswith(("java/", "javax/", "net/minecraft/", "com/mojang/", "net/neoforged/")):
        return None
    for mid, m in idx.items():
        jar = m["jar"]
        if jar not in _CLASS_CACHE:
            try:
                with zipfile.ZipFile(jar) as z:
                    _CLASS_CACHE[jar] = set(z.namelist())
            except (OSError, zipfile.BadZipFile):
                _CLASS_CACHE[jar] = set()
        if entry in _CLASS_CACHE[jar]:
            return mid
    return None
