"""purpose command: one row per captured item with a rule-based purpose.

Reads a schema 3 snapshot and the ordered rules in ``purpose_rules.json``. Every item gets a row;
the first matching rule sets ``purpose`` and the rule id, and the next match with a different purpose
sets ``purpose_2``. Items no rule matches get ``unflagged``. Nothing is edited by hand: change the
rules and run again. The summary's first lines prove completeness (rows equal items, unflagged count).
"""
from __future__ import annotations

import csv
import fnmatch
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from ..graph import SnapshotGraph, _loot_items_from_table
from .mod_edges import recipe_refs

UNFLAGGED = "unflagged"
DEFAULT_RULES = Path(__file__).resolve().parent.parent / "purpose_rules.json"
LOOT_SOURCE_CAP = 5
CSV_COLUMNS = [
    "item", "mod", "name", "tags", "recipes_making", "recipes_using",
    "loot_count", "loot_sources", "purpose", "rule", "purpose_2", "rule_2",
]


def load_rules(path: str | Path) -> list[dict[str, Any]]:
    """Return the rules in evaluation order, each tagged with its stage.

    Raises ValueError naming the rule id when an id, purpose or match field is missing or the wrong type.
    """
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    rules: list[dict[str, Any]] = []
    seen: set[str] = set()
    for stage, key in (("tag", "tag_rules"), ("id", "id_rules"), ("mod", "mod_defaults")):
        for r in data.get(key, []):
            rid = r.get("id")
            if not rid or rid in seen:
                raise ValueError(f"rule id missing or duplicated: {rid!r}")
            seen.add(rid)
            if not r.get("purpose") or r["purpose"] == UNFLAGGED:
                raise ValueError(f"rule {rid}: purpose missing or reserved")
            rule = dict(r, stage=stage)
            if stage == "tag" and not _is_str_list(r.get("tag")):
                raise ValueError(f"rule {rid}: tag must be a non-empty list of strings")
            if stage == "id":
                if not isinstance(r.get("id_regex"), str) or not r["id_regex"]:
                    raise ValueError(f"rule {rid}: id_regex must be a non-empty string")
                try:
                    rule["_re"] = re.compile(r["id_regex"])
                except re.error as e:
                    raise ValueError(f"rule {rid}: id_regex does not compile: {e}") from e
                if "mods" in r and not _is_str_list(r["mods"]):
                    raise ValueError(f"rule {rid}: mods must be a non-empty list of strings")
            if stage == "mod" and (not isinstance(r.get("mod"), str) or not r["mod"]):
                raise ValueError(f"rule {rid}: mod must be a non-empty string")
            rules.append(rule)
    return rules


def _is_str_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(v, str) and v for v in value)


def _matches(rule: dict[str, Any], item_id: str, mod: str, tags: list[str]) -> bool:
    stage = rule["stage"]
    if stage == "tag":
        pats = rule["tag"]
        return any(fnmatch.fnmatchcase(t, p) for t in tags for p in pats)
    if stage == "id":
        if rule.get("mods") and mod not in rule["mods"]:
            return False
        return bool(rule["_re"].search(item_id.split(":", 1)[-1]))
    return mod == rule["mod"]


def classify(item_id: str, mod: str, tags: list[str], rules: list[dict[str, Any]]) -> tuple[str, str, str, str]:
    """Return (purpose, rule, purpose_2, rule_2). Unmatched gives ('unflagged', '', '', '')."""
    first: tuple[str, str] | None = None
    for rule in rules:
        if not _matches(rule, item_id, mod, tags):
            continue
        if first is None:
            first = (rule["purpose"], rule["id"])
        elif rule["purpose"] != first[0]:
            return first[0], first[1], rule["purpose"], rule["id"]
    if first:
        return first[0], first[1], "", ""
    return UNFLAGGED, "", "", ""


def _tag_members(raw_tags: dict[str, list[str]]) -> dict[str, set[str]]:
    """Tag id -> item ids, following nested #tags. Only tags the snapshot holds."""
    cleaned = {(k[1:] if k.startswith("#") else k): v for k, v in raw_tags.items()}
    cache: dict[str, set[str]] = {}

    def resolve(tag: str, seen: frozenset[str]) -> set[str]:
        if tag in cache:
            return cache[tag]
        out: set[str] = set()
        for m in cleaned.get(tag, []):
            if m.startswith("#"):
                n = m[1:]
                if n not in seen:
                    out |= resolve(n, seen | {tag})
            else:
                out.add(m)
        cache[tag] = out
        return out

    return {t: resolve(t, frozenset()) for t in cleaned}


def _display_name(data: dict[str, Any]) -> str:
    for k in ("name", "display_name", "displayName"):
        if isinstance(data.get(k), str):
            return data[k]
    return ""


def compute(g: SnapshotGraph, rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per snapshot item, sorted by item id. Pure."""
    members = _tag_members(g.item_tags)

    making: dict[str, int] = defaultdict(int)
    for item, rids in g.producers.items():
        making[item] = len(rids)

    using: dict[str, int] = defaultdict(int)
    for recipe in g.recipes.values():
        items, tags = recipe_refs(recipe)
        used = set(items)
        for t in tags:
            used |= members.get(t, set())
        for i in used:
            using[i] += 1

    loot: dict[str, list[str]] = defaultdict(list)
    for kind, tables in g.sources.items():
        if isinstance(tables, dict):
            for tid, table in tables.items():
                for i in set(_loot_items_from_table(table)):
                    loot[i].append(tid)

    rows: list[dict[str, Any]] = []
    for item_id in sorted(g.items):
        data = g.items[item_id] or {}
        mod = data.get("mod") or (item_id.split(":", 1)[0] if ":" in item_id else "minecraft")
        tags = sorted(data.get("tags", []))
        purpose, rule, purpose_2, rule_2 = classify(item_id, mod, tags, rules)
        sources = sorted(loot.get(item_id, []))
        rows.append({
            "item": item_id, "mod": mod, "name": _display_name(data), "tags": tags,
            "recipes_making": making.get(item_id, 0), "recipes_using": using.get(item_id, 0),
            "loot_count": len(sources), "loot_sources": sources[:LOOT_SOURCE_CAP],
            "purpose": purpose, "rule": rule, "purpose_2": purpose_2, "rule_2": rule_2,
        })
    return rows


def write_csv(rows: list[dict[str, Any]], path: Path) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(CSV_COLUMNS)
        for r in rows:
            w.writerow([
                ";".join(r[c]) if isinstance(r[c], list) else r[c] for c in CSV_COLUMNS
            ])


def summary_md(rows: list[dict[str, Any]], total_items: int, snapshot_name: str) -> str:
    unflagged = [r for r in rows if r["purpose"] == UNFLAGGED]
    per_purpose: dict[str, int] = defaultdict(int)
    per_mod: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    providers: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in rows:
        per_purpose[r["purpose"]] += 1
        per_mod[r["mod"]][r["purpose"]] += 1
        providers[r["purpose"]][r["mod"]] += 1

    ok = "OK" if len(rows) == total_items else "MISMATCH"
    lines = [
        f"# Item purpose summary ({snapshot_name})",
        "",
        f"- Items in snapshot: {total_items}",
        f"- Rows written: {len(rows)} ({ok}: rows equal items)",
        f"- Unflagged (no rule matched): {len(unflagged)}",
        "",
        "## Items per purpose",
        "",
        "| Purpose | Items | Mods |",
        "| --- | ---: | ---: |",
    ]
    order = sorted(per_purpose, key=lambda p: (p == UNFLAGGED, -per_purpose[p], p))
    for p in order:
        lines.append(f"| {p} | {per_purpose[p]} | {len(providers[p])} |")

    lines += ["", "## Items per mod per purpose", ""]
    for mod in sorted(per_mod, key=lambda m: (-sum(per_mod[m].values()), m)):
        counts = per_mod[mod]
        parts = ", ".join(f"{p} {counts[p]}" for p in sorted(counts, key=lambda p: (p == UNFLAGGED, -counts[p], p)))
        lines.append(f"- **{mod}** ({sum(counts.values())}): {parts}")

    lines += ["", "## Overlap: mods that provide each purpose", ""]
    for p in order:
        mods = providers[p]
        parts = ", ".join(f"{m} ({mods[m]})" for m in sorted(mods, key=lambda m: (-mods[m], m)))
        lines.append(f"- **{p}** ({len(mods)} mods): {parts}")
    lines.append("")
    return "\n".join(lines)


def run(snapshot_path: str, rules_path: str | None, out_dir: str | None, output_format: str = "text") -> int:
    """Write purpose.csv and purpose-summary.md beside the snapshot. Exit 0, or 1 if rows != items."""
    snap = Path(snapshot_path)
    try:
        g = SnapshotGraph.from_path(snap)
    except FileNotFoundError:
        print(f"error: snapshot not found: {snapshot_path}", file=sys.stderr)
        return 2
    try:
        rules = load_rules(rules_path or DEFAULT_RULES)
    except (OSError, ValueError, re.error, json.JSONDecodeError) as e:
        print(f"error: rules: {e}", file=sys.stderr)
        return 2

    rows = compute(g, rules)
    total = len(g.items)
    out = Path(out_dir) if out_dir else snap.parent
    out.mkdir(parents=True, exist_ok=True)
    write_csv(rows, out / "purpose.csv")
    md = summary_md(rows, total, snap.name)
    (out / "purpose-summary.md").write_text(md, encoding="utf-8")

    unflagged = sum(1 for r in rows if r["purpose"] == UNFLAGGED)
    if output_format == "json":
        print(json.dumps({"items": total, "rows": len(rows), "unflagged": unflagged, "out": str(out)}, indent=2))
    else:
        print(f"items {total}, rows {len(rows)}, unflagged {unflagged}")
        print(f"wrote {out / 'purpose.csv'}")
        print(f"wrote {out / 'purpose-summary.md'}")
    return 0 if len(rows) == total else 1
