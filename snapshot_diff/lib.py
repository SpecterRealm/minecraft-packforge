"""Core diff logic for schema 3 snapshots.  Pure functions, no I/O."""
from __future__ import annotations

from typing import Any


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _diff_dict(a: dict, b: dict) -> tuple[list, list, list]:
    """Return (added_keys, removed_keys, changed_keys) between two flat dicts."""
    ka, kb = set(a), set(b)
    added = sorted(kb - ka)
    removed = sorted(ka - kb)
    changed = sorted(k for k in ka & kb if a[k] != b[k])
    return added, removed, changed


# ---------------------------------------------------------------------------
# per-section diff functions
# ---------------------------------------------------------------------------

def diff_items(a_items: dict, b_items: dict) -> dict:
    added, removed, changed_keys = _diff_dict(a_items, b_items)
    changed = []
    for k in changed_keys:
        ai, bi = a_items[k], b_items[k]
        fields = [f for f in ("mod", "stack", "tags") if ai.get(f) != bi.get(f)]
        changed.append({"id": k, "mod": bi.get("mod", ""), "changed_fields": fields})
    return {
        "added": [{"id": k, "mod": b_items[k].get("mod", "")} for k in added],
        "removed": [{"id": k, "mod": a_items[k].get("mod", "")} for k in removed],
        "changed": changed,
    }


def diff_recipes(a_recipes: dict, b_recipes: dict) -> dict:
    added, removed, changed_keys = _diff_dict(a_recipes, b_recipes)
    return {
        "added": [{"id": k, "type": b_recipes[k].get("type", "")} for k in added],
        "removed": [{"id": k, "type": a_recipes[k].get("type", "")} for k in removed],
        "changed": [{"id": k, "type": b_recipes[k].get("type", "")} for k in changed_keys],
    }


def diff_tag_registry(a_reg: dict, b_reg: dict) -> dict:
    added, removed, changed_keys = _diff_dict(a_reg, b_reg)
    changed = []
    for k in changed_keys:
        sa, sb = set(a_reg[k]), set(b_reg[k])
        changed.append({
            "tag": k,
            "members_added": sorted(sb - sa),
            "members_removed": sorted(sa - sb),
        })
    return {
        "added": [{"tag": k, "count": len(b_reg[k])} for k in added],
        "removed": [{"tag": k, "count": len(a_reg[k])} for k in removed],
        "changed": changed,
    }


def diff_tags(a_tags: dict, b_tags: dict) -> dict:
    result = {}
    registries = sorted(set(a_tags) | set(b_tags))
    for reg in registries:
        result[reg] = diff_tag_registry(a_tags.get(reg, {}), b_tags.get(reg, {}))
    return result


def diff_source_kind(a_kind: dict, b_kind: dict) -> dict:
    added, removed, changed_keys = _diff_dict(a_kind, b_kind)
    return {
        "added": sorted(added),
        "removed": sorted(removed),
        "changed": sorted(changed_keys),
    }


def diff_sources(a_sources: dict, b_sources: dict) -> dict:
    result = {}
    kinds = sorted(set(a_sources) | set(b_sources))
    for kind in kinds:
        result[kind] = diff_source_kind(a_sources.get(kind, {}), b_sources.get(kind, {}))
    return result


# ---------------------------------------------------------------------------
# top-level
# ---------------------------------------------------------------------------

def diff_snapshots(a: dict, b: dict) -> dict:
    """Diff two schema 3 snapshots. Returns a structured dict."""
    return {
        "meta": {
            "a": a.get("meta", {}),
            "b": b.get("meta", {}),
        },
        "items": diff_items(a.get("items", {}), b.get("items", {})),
        "recipes": diff_recipes(a.get("recipes", {}), b.get("recipes", {})),
        "tags": diff_tags(a.get("tags", {}), b.get("tags", {})),
        "sources": diff_sources(a.get("sources", {}), b.get("sources", {})),
    }


# ---------------------------------------------------------------------------
# text formatter
# ---------------------------------------------------------------------------

def _counts(section: dict) -> str:
    added = len(section.get("added", []))
    removed = len(section.get("removed", []))
    changed = len(section.get("changed", []))
    parts = []
    if added:
        parts.append(f"+{added}")
    if removed:
        parts.append(f"-{removed}")
    if changed:
        parts.append(f"~{changed}")
    return " ".join(parts) if parts else "no change"


def format_text(result: dict, label: str = "") -> str:
    lines = []
    if label:
        lines.append(f"=== {label} ===")

    meta_a = result["meta"]["a"]
    meta_b = result["meta"]["b"]
    lines.append(f"A: {meta_a.get('run','?')} {meta_a.get('date','')[:10]} pack {meta_a.get('pack_version','?')}")
    lines.append(f"B: {meta_b.get('run','?')} {meta_b.get('date','')[:10]} pack {meta_b.get('pack_version','?')}")
    lines.append("")

    # items
    items = result["items"]
    lines.append(f"items        {_counts(items)}")
    for e in items["added"][:5]:
        lines.append(f"  + {e['id']}  ({e['mod']})")
    if len(items["added"]) > 5:
        lines.append(f"  ... and {len(items['added']) - 5} more added")
    for e in items["removed"][:5]:
        lines.append(f"  - {e['id']}  ({e['mod']})")
    if len(items["removed"]) > 5:
        lines.append(f"  ... and {len(items['removed']) - 5} more removed")
    for e in items["changed"][:5]:
        lines.append(f"  ~ {e['id']}  fields: {', '.join(e['changed_fields'])}")
    if len(items["changed"]) > 5:
        lines.append(f"  ... and {len(items['changed']) - 5} more changed")

    # recipes
    recipes = result["recipes"]
    lines.append(f"recipes      {_counts(recipes)}")
    for e in recipes["added"][:5]:
        lines.append(f"  + {e['id']}  ({e['type']})")
    if len(recipes["added"]) > 5:
        lines.append(f"  ... and {len(recipes['added']) - 5} more added")
    for e in recipes["removed"][:5]:
        lines.append(f"  - {e['id']}  ({e['type']})")
    if len(recipes["removed"]) > 5:
        lines.append(f"  ... and {len(recipes['removed']) - 5} more removed")
    for e in recipes["changed"][:5]:
        lines.append(f"  ~ {e['id']}  ({e['type']})")
    if len(recipes["changed"]) > 5:
        lines.append(f"  ... and {len(recipes['changed']) - 5} more changed")

    # tags
    tags = result["tags"]
    for reg, reg_diff in tags.items():
        lines.append(f"tags.{reg:<8} {_counts(reg_diff)}")
        for e in reg_diff["added"][:3]:
            lines.append(f"  + {e['tag']}  ({e['count']} members)")
        if len(reg_diff["added"]) > 3:
            lines.append(f"  ... and {len(reg_diff['added']) - 3} more added")
        for e in reg_diff["removed"][:3]:
            lines.append(f"  - {e['tag']}  ({e['count']} members)")
        if len(reg_diff["removed"]) > 3:
            lines.append(f"  ... and {len(reg_diff['removed']) - 3} more removed")
        for e in reg_diff["changed"][:3]:
            ma = e["members_added"]
            mr = e["members_removed"]
            lines.append(f"  ~ {e['tag']}  +{len(ma)} -{len(mr)} members")
        if len(reg_diff["changed"]) > 3:
            lines.append(f"  ... and {len(reg_diff['changed']) - 3} more changed")

    # sources
    sources = result["sources"]
    for kind, kind_diff in sources.items():
        lines.append(f"sources.{kind:<6} {_counts(kind_diff)}")
        for t in kind_diff["added"][:3]:
            lines.append(f"  + {t}")
        if len(kind_diff["added"]) > 3:
            lines.append(f"  ... and {len(kind_diff['added']) - 3} more added")
        for t in kind_diff["removed"][:3]:
            lines.append(f"  - {t}")
        if len(kind_diff["removed"]) > 3:
            lines.append(f"  ... and {len(kind_diff['removed']) - 3} more removed")
        for t in kind_diff["changed"][:3]:
            lines.append(f"  ~ {t}")
        if len(kind_diff["changed"]) > 3:
            lines.append(f"  ... and {len(kind_diff['changed']) - 3} more changed")

    return "\n".join(lines)
