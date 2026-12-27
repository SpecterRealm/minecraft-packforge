#!/usr/bin/env python3
"""Finish a modpack-lab run: build the snapshot, add its meta block, and rotate the capture folder.

  capture.py finalize --pack DIR --capture DIR [--raw FILE] [--log FILE ...] [--baseline] [--kubejs-off]

The exporter script writes <raw> directly. If that file is missing or incomplete, the "[LABDUMP]" lines in the
given logs are used instead and meta.capture_method says "log-fallback".

The capture folder holds at most three files and is never committed to git:
  baseline.json  a run with the pack's KubeJS turned off (only replaced by a --baseline run)
  current.json   the latest normal run
  previous.json  the run before current
A normal run moves current to previous (the old previous is dropped) and writes current. A baseline run
replaces baseline.json and touches nothing else. An incomplete snapshot is refused and nothing is rotated.

Snapshot format (schema 3), documented in docs/capture-schema.md:
  meta, items {id: {mod, stack, tags}}, tags {item|block|fluid: {tag: [ids]}}, recipes {id: raw json},
  sources {block|entity|chest|fishing|archaeology|other: {loot table id: table json}}, gaps, done.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from parse_log import parse  # noqa: E402

TOOL = "modpack-lab"
TOOL_VERSION = "0.3.0"
SCHEMA = 3
GAPS = ["worldgen features", "villager trades", "global loot modifiers"]
SOURCE_KINDS = ("block", "entity", "chest", "fishing", "archaeology", "other")
TAG_KINDS = ("item", "block", "fluid")
NAMES = ("baseline.json", "current.json", "previous.json")


def toml_value(text: str, key: str, section: str | None = None) -> str:
    """First `key = "value"` in the file, or inside [section] when one is given."""
    if section:
        m = re.search(rf"(?ms)^\[{re.escape(section)}\]\s*\n(.*?)(?=^\[|\Z)", text)
        text = m.group(1) if m else ""
    m = re.search(rf'(?m)^{re.escape(key)}\s*=\s*"([^"]*)"', text)
    return m.group(1) if m else ""


def mod_list_hash(pack: Path) -> tuple[str, int]:
    """sha256 over every mods/*.pw.toml (name and content), sorted, plus how many mods there are."""
    h = hashlib.sha256()
    files = sorted((pack / "mods").glob("*.pw.toml"))
    for f in files:
        h.update(f.name.encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest(), len(files)


def build_meta(pack: Path, *, baseline: bool, kubejs_off: bool, method: str, now: datetime | None = None) -> dict:
    ptxt = (pack / "pack.toml").read_text(encoding="utf-8")
    digest, count = mod_list_hash(pack)
    return {
        "tool": TOOL,
        "tool_version": TOOL_VERSION,
        "date": (now or datetime.now(timezone.utc)).isoformat(),
        "pack": toml_value(ptxt, "name"),
        "pack_version": toml_value(ptxt, "version"),
        "minecraft": toml_value(ptxt, "minecraft", "versions"),
        "neoforge": toml_value(ptxt, "neoforge", "versions"),
        "mod_count": count,
        "mod_list_hash": digest,
        "run": "baseline" if baseline else "current",
        "kubejs": "disabled" if kubejs_off else "enabled",
        "capture_method": method,
    }


def load_raw(path: Path | None) -> dict | None:
    if not path or not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not data.get("done") or not isinstance(data.get("recipes"), dict):
        return None
    return {"recipes": data["recipes"], "tags": data.get("tags", {}), "items": data.get("items", {}),
            "loot": data.get("loot", {}), "done": data["done"], "bad_lines": 0}


def normalize_tags(tags: dict) -> dict:
    """Schema 3 tags are {item, block, fluid}. A flat {tag: [ids]} map (schema 2 and the log lines) is item tags."""
    if isinstance(tags, dict) and tags and set(tags) <= set(TAG_KINDS) and all(isinstance(v, dict) for v in tags.values()):
        out = {k: dict(tags.get(k, {})) for k in TAG_KINDS}
    else:
        out = {"item": dict(tags or {}), "block": {}, "fluid": {}}
    return {k: {n: sorted(set(ids)) for n, ids in sorted(v.items())} for k, v in out.items()}


def build_items(raw_items: dict, item_tags: dict) -> dict:
    """{id: {mod, stack, tags}} for the whole item registry; tags are the item tags that list the item."""
    by_item: dict[str, list[str]] = {}
    for tag, ids in item_tags.items():
        for i in ids:
            by_item.setdefault(i, []).append(tag)
    return {i: {"mod": i.partition(":")[0], "stack": raw_items[i], "tags": sorted(by_item.get(i, []))}
            for i in sorted(raw_items)}


def classify_loot(table_id: str) -> str:
    path = table_id.partition(":")[2] or table_id
    if path.startswith("blocks/"):
        return "block"
    if path.startswith("entities/"):
        return "entity"
    if path.startswith("chests/"):
        return "chest"
    if path.startswith("gameplay/fishing"):
        return "fishing"
    if path.startswith("archaeology/"):
        return "archaeology"
    return "other"


def build_sources(loot: dict) -> dict:
    out: dict[str, dict] = {k: {} for k in SOURCE_KINDS}
    for tid in sorted(loot):
        out[classify_loot(tid)][tid] = loot[tid]
    return out


LOOT_RE = re.compile(r"^data/([^/]+)/loot_tables?/(.+)\.json$")


def scan_loot(server: Path) -> dict:
    """Loot tables read from files: vanilla server jars, mod jars, KubeJS data and datapacks (later ones win).

    Used only when the exporter could not read them from the running server. It cannot see tables a KubeJS script
    changes at run time, only the ones shipped as files."""
    loot: dict[str, dict] = {}

    def add(ns: str, rest: str, blob: bytes) -> None:
        try:
            loot[f"{ns}:{rest}"] = json.loads(blob.decode("utf-8"))
        except ValueError:
            pass

    jars = sorted(server.glob("libraries/net/minecraft/**/*.jar")) + sorted(server.glob("*.jar"))
    jars += sorted((server / "mods").glob("*.jar"))
    for jar in jars:
        try:
            with zipfile.ZipFile(jar) as z:
                for name in z.namelist():
                    m = LOOT_RE.match(name)
                    if m:
                        add(m.group(1), m.group(2), z.read(name))
        except (OSError, zipfile.BadZipFile):
            continue
    for root in [server / "kubejs" / "data", *sorted(server.glob("*/datapacks/*/data"))]:
        for f in sorted(root.glob("*/loot_table*/**/*.json")):
            m = LOOT_RE.match("data/" + f.relative_to(root).as_posix())
            if m:
                add(m.group(1), m.group(2), f.read_bytes())
    return loot


def rotate(capture: Path, snapshot: dict, *, baseline: bool) -> Path:
    """Write the snapshot into the capture folder following the three-file rule. Returns the written path."""
    if not snapshot.get("done"):
        raise ValueError("snapshot is incomplete (the exporter never reported done); nothing rotated")
    capture.mkdir(parents=True, exist_ok=True)
    tmp = capture / ".new.tmp"
    tmp.write_text(json.dumps(snapshot, indent=1, sort_keys=True), encoding="utf-8")
    if baseline:
        target = capture / "baseline.json"
    else:
        target = capture / "current.json"
        if target.exists():
            os.replace(target, capture / "previous.json")  # replaces (drops) the old previous
    os.replace(tmp, target)
    return target


def finalize(pack: Path, capture: Path, raw: Path | None, logs: list[str], *, baseline: bool, kubejs_off: bool,
             server: Path | None = None, file_method: str = "file") -> int:
    snap = load_raw(raw)
    method = file_method
    if snap is None:
        method = "log-fallback"
        snap = parse(logs)
        snap.update({"items": {}, "loot": {}})
        print("WARN: the exporter did not write its file; read the [LABDUMP] log lines instead "
              "(the direct file write is not working on this KubeJS version). The snapshot has recipes and the "
              "tags they use, but no items or loot tables.", file=sys.stderr)
    if not snap.get("done"):
        print("the exporter never reported done; nothing written to the capture folder", file=sys.stderr)
        return 2
    if method == file_method and not snap.get("recipes") and logs:
        # A new world loads the scripts twice: the recipe event runs in the first load, and the second load (which
        # writes the file) starts empty. The first load printed every recipe and tag, so take them from the log.
        logged = parse(logs)
        if logged["recipes"]:
            snap["recipes"] = logged["recipes"]
            if not any((snap.get("tags") or {}).values()):
                snap["tags"] = {"item": logged["tags"]}
            method = file_method + "+log-recipes"
            print(f"NOTE: the recipes came from the log ({len(logged['recipes'])}): the world loaded the scripts twice.",
                  file=sys.stderr)
    if not snap.get("recipes") and not snap.get("items"):
        print("the capture is empty (no recipes and no items); nothing written to the capture folder. "
              "Install the exporter again and open a new world.", file=sys.stderr)
        return 2
    loot_method = "server" if snap.get("loot") else "none"
    if not snap.get("loot") and server and method == file_method:
        snap["loot"] = scan_loot(server)
        loot_method = "jar-scan" if snap["loot"] else "none"
        if loot_method == "jar-scan":
            print("WARN: the exporter could not read loot tables from the server; read them from the jars and "
                  "data folders instead (meta.loot_method: jar-scan)", file=sys.stderr)
    tags = normalize_tags(snap.pop("tags", {}))
    items = build_items(snap.pop("items", {}), tags["item"])
    sources = build_sources(snap.pop("loot", {}))
    snap.pop("bad_lines", None)
    meta = build_meta(pack, baseline=baseline, kubejs_off=kubejs_off, method=method)
    meta["loot_method"] = loot_method
    snap.update({"schema": SCHEMA, "source": "server", "meta": meta, "items": items, "tags": tags,
                 "sources": sources, "gaps": GAPS})
    target = rotate(capture, snap, baseline=baseline)
    print(f"{len(items)} items, {sum(len(v) for v in tags.values())} tags, {len(snap['recipes'])} recipes, "
          f"{sum(len(v) for v in sources.values())} loot tables -> {target} (capture method: {method})")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("finalize")
    f.add_argument("--pack", required=True)
    f.add_argument("--capture", required=True)
    f.add_argument("--raw")
    f.add_argument("--log", action="append", default=[])
    f.add_argument("--baseline", action="store_true")
    f.add_argument("--kubejs-off", action="store_true")
    f.add_argument("--server", help="the server folder, read for loot tables when the exporter could not")
    a = ap.parse_args()
    return finalize(Path(a.pack), Path(a.capture), Path(a.raw) if a.raw else None, a.log,
                    baseline=a.baseline, kubejs_off=a.kubejs_off or a.baseline,
                    server=Path(a.server) if a.server else None)


if __name__ == "__main__":
    sys.exit(main())
