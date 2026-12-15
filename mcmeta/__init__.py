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


def _vkey_mc(v: str) -> tuple:
    return tuple(int(x) if x.isdigit() else 0 for x in v.split("."))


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


# ── What each release added ─────────────────────────────────────────────────────
# Two sources, for two readers: Mojang's own patch notes (what they say changed and why it matters) and the game's
# data generator run on each release's server jar (every item, block, mob, biome… it has; diffed between releases,
# it shows what came in, including things the notes skip).

NOTES = "https://launchercontent.mojang.com/v2/javaPatchNotes.json"
NOTES_BASE = "https://launchercontent.mojang.com/v2/"


def notes_sections(body: str) -> list[dict]:
    """Patch-note HTML as [{heading, items: [text]}]: headings start a section, paragraphs and list items go in it."""
    from html.parser import HTMLParser

    class P(HTMLParser):
        def __init__(self):
            super().__init__()
            self.out, self.buf, self.tag = [{"heading": "", "items": []}], [], None

        def handle_starttag(self, tag, attrs):
            if tag in ("h1", "h2", "h3", "h4", "p", "li"):
                self.flush()
                self.tag = tag

        def handle_endtag(self, tag):
            if tag in ("h1", "h2", "h3", "h4", "p", "li"):
                self.flush()

        def handle_data(self, data):
            self.buf.append(data)

        def flush(self):
            text = re.sub(r"\s+", " ", "".join(self.buf)).strip()
            self.buf = []
            if not text:
                return
            if self.tag in ("h1", "h2", "h3", "h4"):
                self.out.append({"heading": text, "level": int(self.tag[1]), "items": []})
            else:
                self.out[-1]["items"].append(text)

    p = P()
    p.feed(body)
    p.flush()
    return [s for s in p.out if s["heading"] or s["items"]]


def fetch_notes(out_dir: Path) -> int:
    """Mojang's patch notes for every full release, one file per release."""
    out_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    for e in json.loads(_get(NOTES))["entries"]:
        if e.get("type") != "release":
            continue
        f = out_dir / f"{e['version']}.json"
        if f.exists():
            continue
        body = json.loads(_get(NOTES_BASE + e["contentPath"])).get("body", "")
        f.write_text(json.dumps({"version": e["version"], "title": e["title"], "date": e["date"][:10],
                                 "image": NOTES_BASE.rstrip("/") + e["image"]["url"] if e.get("image") else "",
                                 "sections": notes_sections(body)}, indent=1), encoding="utf-8")
        n += 1
    return n


def registries_of(report: dict) -> dict[str, list[str]]:
    """{registry: [ids]} from the data generator's reports/registries.json, short names (item, block, entity_type…)."""
    return {k.split(":", 1)[1]: sorted(v.get("entries", {})) for k, v in report.items()}


_PLURAL = {"recipes": "recipe", "loot_tables": "loot_table", "advancements": "advancement", "structures": "structure",
           "item_modifiers": "item_modifier", "predicates": "predicate", "functions": "function"}


def data_ids(root: Path) -> dict[str, list[str]]:
    """Data-driven content the generator writes (biomes, enchantments, recipes, structures…): {kind: [ids]}.
    Folder names that went singular in 1.21 are made singular so releases compare. Tags are left out."""
    out: dict[str, set] = {}
    if not root.exists():
        return {}
    for f in root.rglob("*.json"):
        rel = f.relative_to(root).parts
        if rel[0] == "tags" or len(rel) < 2:
            continue
        top = _PLURAL.get(rel[0], rel[0])
        kind = "/".join([top, *rel[1:-1]]) if top == "worldgen" else top
        sub = "/".join(rel[1:-1]) if top != "worldgen" else ""
        out.setdefault(kind, set()).add("minecraft:" + (sub + "/" if sub else "") + f.stem)
    return {k: sorted(v) for k, v in out.items()}


def diff(older: dict, newer: dict) -> dict[str, dict]:
    """{registry: {added: [...], removed: [...]}} for registries that changed."""
    out = {}
    for reg in sorted(set(older) | set(newer)):
        a, b = set(older.get(reg, [])), set(newer.get(reg, []))
        if a != b:
            out[reg] = {"added": sorted(b - a), "removed": sorted(a - b)}
    return out


DOCKER_JAVA = {17: "eclipse-temurin:17-jre", 21: "eclipse-temurin:21-jre", 25: "eclipse-temurin:25-jre"}


def java_needed(mc: str) -> int:
    """Java major version a release's server needs: 26.x needs 25, 1.20.5 and later 21, older 17."""
    v = _vkey_mc(mc)
    return 25 if v >= (26,) else 21 if v >= (1, 20, 5) else 17


def java_command(java: str, work: Path) -> list[str]:
    """`java` on this machine, or `docker:<image>` to run Java in a throwaway container with only the work folder
    mounted, so nothing is installed here and the local Java and its settings play no part."""
    if java.startswith("docker:"):
        return ["docker", "run", "--rm", "-v", f"{work}:/w", "-w", "/w", java[7:], "java"]
    return [java]


def export_registries(mc: str, java: str, out_dir: Path, work: Path) -> Path:
    """Download one release's server jar, run the data generator's reports (no server is started, so no EULA), keep
    reports/registries.json as <mc>.json, and delete the jar. `java` is a path or docker:<image>."""
    import shutil
    import subprocess
    man = json.loads(_get(SOURCES["mojang"]))
    url = next(v["url"] for v in man["versions"] if v["id"] == mc)
    server = json.loads(_get(url))["downloads"]["server"]
    tmp = work / mc
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    jar = tmp / "server.jar"
    req = urllib.request.Request(server["url"], headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=300) as r, open(jar, "wb") as f:
        shutil.copyfileobj(r, f)
    import hashlib
    if hashlib.sha1(jar.read_bytes()).hexdigest() != server["sha1"]:
        raise RuntimeError(f"{mc}: server jar checksum does not match Mojang's")
    run = subprocess.run([*java_command(java, tmp.resolve()), "-DbundlerMainClass=net.minecraft.data.Main", "-jar", "server.jar", "--reports", "--server", "--output", "out"],
                         cwd=tmp, capture_output=True, text=True, timeout=900)
    rep = tmp / "out" / "reports" / "registries.json"
    if not rep.exists():
        raise RuntimeError(f"{mc}: data generator wrote no registries ({run.stderr.strip()[-300:]})")
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / f"{mc}.json"
    regs = registries_of(json.loads(rep.read_text(encoding="utf-8")))
    regs.update(data_ids(tmp / "out" / "data" / "minecraft"))
    dest.write_text(json.dumps(regs), encoding="utf-8")
    if (tmp / "eula.txt").exists():
        raise RuntimeError(f"{mc}: the data generator wrote eula.txt; stopping to check")
    shutil.rmtree(tmp, ignore_errors=True)
    return dest


SUPPORTED_FROM = "1.20"      # older releases are left out until someone scans and checks them

# Kinds a player sees, in the order to show them; everything else is "under the hood".
SHOWN = [("entity_type", "Mobs and entities"), ("item", "Items"), ("block", "Blocks"), ("worldgen/biome", "Biomes"),
         ("worldgen/structure", "Structures"), ("enchantment", "Enchantments"), ("mob_effect", "Effects"), ("potion", "Potions"),
         ("trim_pattern", "Armor trims"), ("trim_material", "Trim materials"), ("painting_variant", "Paintings"),
         ("jukebox_song", "Music discs"), ("banner_pattern", "Banner patterns"), ("instrument", "Instruments"),
         ("wolf_variant", "Wolf variants"), ("recipe", "Recipes"), ("advancement", "Advancements")]


def changes(older: dict, newer: dict) -> dict:
    """What a newer release added and removed against an older one, split into what players see and the rest."""
    d = diff(older, newer)
    label = dict(SHOWN)
    shown = [{"kind": k, "label": label[k], **d[k]} for k, _ in SHOWN if k in d]
    rest = [{"kind": k, "added": len(v["added"]), "removed": len(v["removed"])} for k, v in d.items() if k not in label]
    return {"shown": shown, "under_the_hood": rest}


_REG_CACHE: dict = {}


def load_registries(lib: Path, mc: str) -> dict | None:
    f = lib / "minecraft" / "registries" / f"{mc}.json"
    try:
        key = (str(f), f.stat().st_mtime)
        if key not in _REG_CACHE:
            _REG_CACHE[key] = json.loads(f.read_text(encoding="utf-8"))
        return _REG_CACHE[key]
    except (OSError, ValueError):
        return None


_NOTES_CACHE: dict = {}


def load_notes(lib: Path, mc: str) -> dict | None:
    """A release's patch notes, cached by file and mtime like load_registries. Callers share the dict: read only."""
    f = lib / "minecraft" / "notes" / f"{mc}.json"
    try:
        key = (str(f), f.stat().st_mtime)
        if key not in _NOTES_CACHE:
            _NOTES_CACHE[key] = json.loads(f.read_text(encoding="utf-8"))
        return _NOTES_CACHE[key]
    except (OSError, ValueError):
        return None


def history(lib: Path, releases_newest_first: list[str], kind: str, ident: str) -> list[dict]:
    """[{mc, has}] oldest first, for every scanned release: whether that release's game has the thing."""
    out = []
    for mc in reversed(releases_newest_first):
        reg = load_registries(lib, mc)
        if reg is not None:
            out.append({"mc": mc, "has": ident in set(reg.get(kind, []))})
    return out


def note_mentions(lib: Path, mc: str, name: str) -> list[str]:
    """Lines of a release's patch notes that name the thing (whole words, any case)."""
    n = load_notes(lib, mc)
    if not n or not name:
        return []
    rx = re.compile(r"\b" + re.escape(name) + r"s?\b", re.I)
    return [t for s in n["sections"] for t in [s["heading"], *s["items"]] if t and rx.search(t)][:12]


# Kinds whose names are worth linking from patch-note text, most specific first (a mob beats the spawn egg item).
LINKABLE = ["entity_type", "worldgen/biome", "worldgen/structure", "enchantment", "mob_effect", "item", "block",
            "trim_pattern", "painting_variant", "jukebox_song", "instrument"]


def display_name(ident: str) -> str:
    n = ident.split(":")[-1].split("/")[-1].replace("_", " ")
    return n[:1].upper() + n[1:]


def name_index(reg: dict, added: dict[str, list[str]] | None = None) -> dict[str, tuple[str, str]]:
    """{lowercase name: (kind, id)} for linking text to game things; things new in the release win, then LINKABLE order."""
    idx: dict[str, tuple[str, str]] = {}
    order = [(k, (added or {}).get(k, [])) for k in LINKABLE] + [(k, reg.get(k, [])) for k in LINKABLE]
    for kind, ids in order:
        for i in ids:
            n = display_name(i).lower()
            if len(n) >= 3 and n not in idx:
                idx[n] = (kind, i)
    return idx


def link_text(text: str, idx: dict, rx) -> list:
    """Split text into plain strings and [match, kind, id] where a game thing is named. Only matches that start with a
    capital letter count: Mojang capitalises game things ("the Frostbite mob"), so plain words like "stone" stay text."""
    out, pos = [], 0
    for m in rx.finditer(text):
        word = m.group(0)
        if not word[:1].isupper():
            continue
        key = word.lower()
        hit = idx.get(key) or idx.get(key[:-1] if key.endswith("s") else key)
        if not hit:
            continue
        if m.start() > pos:
            out.append(text[pos:m.start()])
        out.append([word, *hit])
        pos = m.end()
    if pos < len(text):
        out.append(text[pos:])
    return out


_LINKED_CACHE: dict = {}


def linked_notes(notes: dict | None, reg: dict | None, added: dict | None = None) -> dict | None:
    """Patch notes with each heading and line split into text and links to the game things it names. Linking runs a
    regex of every game name over every line (half a second for a big release), so the result is kept for as long as
    the same notes and registries are loaded (both come from mtime caches, so a changed file is a new object)."""
    if not notes or not reg:
        return notes
    key = (id(notes), id(reg), json.dumps(added, sort_keys=True) if added else "")
    hit = _LINKED_CACHE.get(key)
    if hit is not None and hit[0] is notes and hit[1] is reg:
        return hit[2]
    out = _linked_notes(notes, reg, added)
    _LINKED_CACHE[key] = (notes, reg, out)
    return out


_WORD = re.compile(r"\w")
_WORD_RUN = re.compile(r"\w+")


def _is_word(text: str, i: int) -> bool:
    return 0 <= i < len(text) and _WORD.match(text, i) is not None


def link_text_fast(text: str, idx: dict, by_first: dict) -> list:
    """link_text without the regex of every name: at each word start, try only the names that begin with that word,
    longest first. Same result as link_text (checked against every release's notes in the tests)."""
    out, pos, i, n = [], 0, 0, len(text)
    while i < n:
        m = _WORD_RUN.search(text, i)
        if not m:
            break
        p, w = m.start(), m.group(0).lower()
        end = None
        for cand in (by_first.get(w, ()), by_first.get(w[:-1], ()) if w.endswith("s") else ()):
            for name in cand:
                e = p + len(name)
                if text[p:e].lower() != name:
                    continue
                if e < n and text[e] in "sS" and _is_word(text, e - 1) != _is_word(text, e + 1):
                    end = e + 1
                elif _is_word(text, e - 1) != _is_word(text, e):
                    end = e
                if end is not None:
                    break
            if end is not None:
                break
        if end is None:
            i = m.end()
            continue
        word = text[p:end]
        i = end
        if not word[:1].isupper():
            continue
        key = word.lower()
        hit = idx.get(key) or idx.get(key[:-1] if key.endswith("s") else key)
        if not hit:
            continue
        if p > pos:
            out.append(text[pos:p])
        out.append([word, *hit])
        pos = end
    if pos < len(text):
        out.append(text[pos:])
    return out


def name_starts(idx: dict) -> dict | None:
    """{first word: [names starting with it, longest first]} for link_text_fast; None when a name does not start with
    a word character (link_text_fast assumes every match starts at a word), so the caller falls back to the regex."""
    by_first: dict[str, list[str]] = {}
    for name in sorted(idx, key=len, reverse=True):
        m = _WORD_RUN.match(name)
        if not m:
            return None
        by_first.setdefault(m.group(0), []).append(name)
    return by_first


def _linked_notes(notes: dict, reg: dict, added: dict | None) -> dict:
    idx = name_index(reg, added)
    by_first = name_starts(idx)
    if by_first is None:
        names = sorted(idx, key=len, reverse=True)
        rx = re.compile(r"\b(?:" + "|".join(re.escape(n) for n in names) + r")s?\b", re.I)
        link = lambda t: link_text(t, idx, rx)
    else:
        link = lambda t: link_text_fast(t, idx, by_first)
    secs = [{**s, "hseg": link(s["heading"]) if s["heading"] else [],
             "segs": [link(t) for t in s["items"]]} for s in notes["sections"]]
    return {**notes, "sections": secs}


def related(reg: dict, ident: str) -> dict[str, list[str]]:
    """Recipes, advancements and loot tables in a release whose id names the thing."""
    stem = ident.split(":")[-1].split("/")[-1]
    rx = re.compile(r"(^|[/_:])" + re.escape(stem) + r"($|[/_])")
    return {k: [i for i in reg.get(k, []) if rx.search(i.split(":")[-1])][:40] for k in ("recipe", "advancement", "loot_table")}


def wiki_thing(ident: str) -> str:
    return "https://minecraft.wiki/w/" + display_name(ident).title().replace(" ", "_")


def catalog(lib: Path, releases_newest_first: list[str], kind: str) -> dict:
    """Every thing of one kind in the newest scanned release, with the first scanned release that had it, plus the
    things that were removed along the way (with the last release that had them)."""
    scanned = [m for m in reversed(releases_newest_first) if load_registries(lib, m) is not None]
    if not scanned:
        return {"scanned": [], "things": []}
    first: dict[str, str] = {}
    last: dict[str, str] = {}
    for mc in scanned:
        for i in load_registries(lib, mc).get(kind, []):
            first.setdefault(i, mc)
            last[i] = mc
    newest = scanned[-1]
    things = [{"id": i, "name": display_name(i), "since": first[i], "gone_after": None if last[i] == newest else last[i]}
              for i in first]
    things.sort(key=lambda t: t["name"].lower())
    return {"scanned": scanned, "oldest": scanned[0], "newest": newest, "things": things}


# What each vanilla enchantment does, in a line. The game itself only ships names; mods such as Enchantment
# Descriptions add a ".desc" text, which the capture picks up and which wins over these.
ENCHANT_DESC = {
    "aqua_affinity": "Mine at normal speed underwater.",
    "bane_of_arthropods": "More damage to spiders, bees, silverfish and endermites, and slows them.",
    "binding_curse": "Curse: once worn, it cannot be taken off until it breaks or you die.",
    "blast_protection": "Less damage and knockback from explosions.",
    "breach": "Mace hits ignore part of the target's armor.",
    "channeling": "A thrown trident calls lightning on its target during a thunderstorm.",
    "density": "Mace smash attacks deal more damage for each block fallen.",
    "depth_strider": "Walk faster underwater.",
    "efficiency": "Mine faster.",
    "feather_falling": "Less fall damage.",
    "fire_aspect": "Sets the target on fire.",
    "fire_protection": "Less fire damage, and burning ends sooner.",
    "flame": "Arrows set targets on fire.",
    "fortune": "More drops from ores and crops.",
    "frost_walker": "Water under your feet freezes into ice you can walk on.",
    "impaling": "More damage to ocean mobs (and, on Bedrock, to anything in water or rain).",
    "infinity": "Shooting does not use up normal arrows (you still need one).",
    "knockback": "Knocks targets further back.",
    "looting": "Mobs drop more loot.",
    "loyalty": "A thrown trident flies back to you.",
    "luck_of_the_sea": "Better treasure when fishing.",
    "lure": "Fish bite sooner.",
    "mending": "Experience you pick up repairs the item.",
    "multishot": "Fires three arrows at once for the cost of one.",
    "piercing": "Arrows pass through several targets.",
    "power": "More arrow damage.",
    "projectile_protection": "Less damage from arrows and other projectiles.",
    "protection": "Less damage from most sources.",
    "punch": "Arrows knock targets further back.",
    "quick_charge": "A crossbow loads faster.",
    "respiration": "Breathe longer underwater.",
    "riptide": "A thrown trident launches you with it, but only in water or rain.",
    "sharpness": "More melee damage.",
    "silk_touch": "Blocks drop themselves instead of what they usually drop.",
    "smite": "More damage to undead mobs.",
    "soul_speed": "Walk faster on soul sand and soul soil.",
    "sweeping_edge": "Sweep attacks hit nearby mobs harder.",
    "swift_sneak": "Move faster while sneaking.",
    "thorns": "Hurts mobs that hit you.",
    "unbreaking": "The item loses durability more slowly.",
    "vanishing_curse": "Curse: the item disappears when you die.",
    "wind_burst": "A mace smash attack launches you back up into the air.",
}
