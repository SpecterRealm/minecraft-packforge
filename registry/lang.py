"""Real item display names: read en_us.json from the mod jars of a pack's instance (and the Minecraft client jar).

A lang file maps translation keys to text; an item's key is item.<namespace>.<path> (blocks: block.…), with
'/' in the path written as '.'.  Result: capture/names.json = {item_id: display name}, only for items in the snapshot.
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

LANG = "en_us.json"


def _read_lang(zf: zipfile.ZipFile, into: dict[str, str]) -> None:
    for entry in zf.namelist():
        parts = entry.split("/")
        if len(parts) == 4 and parts[0] == "assets" and parts[2] == "lang" and parts[3] == LANG:
            try:
                data = json.loads(zf.read(entry).decode("utf-8-sig"))
            except (ValueError, KeyError):
                continue
            into.update({k: v for k, v in data.items() if isinstance(v, str)})


def _read_jar(path: Path, into: dict[str, str]) -> None:
    try:
        with zipfile.ZipFile(path) as zf:
            _read_lang(zf, into)
            # NeoForge jar-in-jar: bundled libraries/mods carry their own assets.
            for entry in zf.namelist():
                if entry.startswith("META-INF/jarjar/") and entry.endswith(".jar"):
                    try:
                        import io
                        with zipfile.ZipFile(io.BytesIO(zf.read(entry))) as inner:
                            _read_lang(inner, into)
                    except (zipfile.BadZipFile, KeyError):
                        pass
    except (zipfile.BadZipFile, OSError):
        pass


def load_lang(mods_dir: Path, minecraft_jar: Path | None = None) -> dict[str, str]:
    """All en_us translations; mods override vanilla, later jars (sorted by name) override earlier ones."""
    lang: dict[str, str] = {}
    if minecraft_jar and minecraft_jar.is_file():
        _read_jar(minecraft_jar, lang)
    for jar in sorted(mods_dir.glob("*.jar")):
        _read_jar(jar, lang)
    return lang


def item_name(item_id: str, lang: dict[str, str]) -> str | None:
    if ":" not in item_id:
        return None
    ns, path = item_id.split(":", 1)
    path = path.replace("/", ".")
    for kind in ("item", "block"):
        name = lang.get(f"{kind}.{ns}.{path}")
        if name:
            return name
    return None


def build_names(item_ids, lang: dict[str, str]) -> dict[str, str]:
    out = {}
    for iid in item_ids:
        n = item_name(iid, lang)
        if n:
            out[iid] = n
    return out


def extract_names(snapshot: Path, mods_dir: Path, out: Path, minecraft_jar: Path | None = None) -> tuple[int, int]:
    """Write names.json; returns (named, total)."""
    items = json.loads(snapshot.read_text()).get("items", {})
    names = build_names(items, load_lang(mods_dir, minecraft_jar))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dict(sorted(names.items())), indent=0, ensure_ascii=False) + "\n")
    return len(names), len(items)
