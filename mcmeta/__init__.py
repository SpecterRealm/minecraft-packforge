"""Minecraft as a whole: every release (Mojang's version list) and which mod loaders have builds for each.

Fetched from the public version lists of Mojang, NeoForge, Forge, Fabric and Quilt (metadata only) and kept in
workspace/library/minecraft.json, so Pack Forge reads a file and never calls out while you browse."""
from __future__ import annotations

import json
import re
import urllib.request
from datetime import date
from pathlib import Path

UA = "packforge/0.1 (modpack planning tool)"
SOURCES = {
    "mojang": "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json",
    "neoforge": "https://maven.neoforged.net/releases/net/neoforged/neoforge/maven-metadata.xml",
    "forge": "https://files.minecraftforge.net/net/minecraftforge/forge/maven-metadata.json",
    "fabric": "https://meta.fabricmc.net/v2/versions/game",
    "quilt": "https://meta.quiltmc.org/v3/versions/game",
}


# Why you would pick each one. Order: the plain game first, then loaders.
LOADERS = [
    {"name": "Vanilla", "short": "V", "color": "#8fc060", "site": "https://www.minecraft.net/",
     "why": "The game as Mojang ships it. Anyone can join without installing anything. Datapacks and resource packs can "
            "still change recipes, loot, world generation and textures; new blocks with their own behaviour need a loader."},
    {"name": "NeoForge", "short": "NF", "color": "#e0a040", "site": "https://neoforged.net/",
     "why": "A community-run fork of Forge. Built for big content mods (machines, dimensions, whole new systems) and for "
            "large packs where many such mods have to work together."},
    {"name": "Forge", "short": "Fo", "color": "#6aa7ff", "site": "https://files.minecraftforge.net/",
     "why": "The long-standing staple. Years of mods and packs were built on it, so it is how you play a large back "
            "catalogue of mods and the packs made from them."},
    {"name": "Fabric", "short": "Fa", "color": "#d0b090", "site": "https://fabricmc.net/",
     "why": "Lightweight and quick to follow new Minecraft versions. Good for performance mods, small focused mods, and "
            "playing a new Minecraft version soon after it comes out."},
    {"name": "Quilt", "short": "Q", "color": "#c58cff", "site": "https://quiltmc.org/",
     "why": "A fork of Fabric that runs most Fabric mods, with extra tools for the people who make mods."},
]


def wiki(mc: str) -> str:
    return f"https://minecraft.wiki/w/Java_Edition_{mc}"


def _get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


def neoforge_mc(v: str) -> str | None:
    """The Minecraft version a NeoForge version is for: 21.1.268 -> 1.21.1, 21.0.5 -> 1.21, 26.4.0.32-beta -> 26.4."""
    m = re.match(r"(\d+)\.(\d+)\.(\d+)", v)
    if not m:
        return None
    a, b, c = m.groups()
    if int(a) >= 26:                                     # year-based Minecraft versions: NeoForge repeats them
        return f"{a}.{b}" + (f".{c}" if c != "0" else "")
    return f"1.{a}" + (f".{b}" if b != "0" else "")


def build(raw: dict) -> dict:
    """{fetched, releases: [{mc, date}], loaders: {name: {mc: {builds, latest, stable}}}} from the raw downloads."""
    man = json.loads(raw["mojang"])
    releases = [{"mc": v["id"], "date": v["releaseTime"][:10]} for v in man["versions"] if v["type"] == "release"]
    known = {r["mc"] for r in releases}
    loaders: dict[str, dict] = {"NeoForge": {}, "Forge": {}, "Fabric": {}, "Quilt": {}}
    for v in re.findall(r"<version>([^<]+)</version>", raw["neoforge"]):
        mc = neoforge_mc(v)
        if mc in known:
            e = loaders["NeoForge"].setdefault(mc, {"builds": 0, "latest": v, "stable": False})
            e["builds"] += 1
            e["latest"] = v
            e["stable"] = e["stable"] or not re.search(r"alpha|beta|snapshot", v)
    for mc, vs in json.loads(raw["forge"]).items():
        if mc in known and vs:
            loaders["Forge"][mc] = {"builds": len(vs), "latest": vs[-1], "stable": True}
    for name in ("fabric", "quilt"):
        for g in json.loads(raw[name]):
            if g["version"] in known:
                loaders[name.title()][g["version"]] = {"builds": None, "latest": None, "stable": bool(g.get("stable"))}
    return {"fetched": date.today().isoformat(), "releases": releases, "loaders": loaders}


def fetch(out: Path) -> dict:
    data = build({k: _get(u) for k, u in SOURCES.items()})
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return data


def load(path: Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
