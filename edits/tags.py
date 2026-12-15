"""Item-tag edits: items the user put in or took out of an item tag, kept apart from the captured snapshot.

Stored in <workspace>/edits/tag-edits.json as
    {"version": 1, "tags": {"<ns:path>": {"add": [item ids], "remove": [item ids]}}}
and applied over the snapshot's item tags when a pack loads. A tag the pack does not have is created by its adds.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

_TAG_ID = re.compile(r"[a-z0-9_.-]+:[a-z0-9_./-]+")


def validate_tag_id(tag) -> str | None:
    """None when tag is a valid item tag id (ns:path, no leading '#'); otherwise the reason."""
    if not isinstance(tag, str) or not tag:
        return "a tag id is needed"
    if tag.startswith("#"):
        return f"write the tag id without '#': {tag[1:]}"
    if not _TAG_ID.fullmatch(tag):
        return (f"'{tag}' is not a tag id: use namespace:path, lowercase letters, digits and _ . - "
                "(the path may also use /)")
    return None


def _unique(items) -> list[str]:
    return list(dict.fromkeys(items))


class TagEditStore:
    def __init__(self, path: Path):
        self.path = path
        self.tags: dict[str, dict[str, list[str]]] = {}
        if path.is_file():
            data = json.loads(path.read_text())
            self.tags = {t: {"add": list(e.get("add", [])), "remove": list(e.get("remove", []))}
                         for t, e in data.get("tags", {}).items()}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": 1, "tags": self.tags}, indent=2, sort_keys=True) + "\n")
        tmp.replace(self.path)

    def _entry(self, tag: str) -> dict[str, list[str]]:
        return self.tags.setdefault(tag, {"add": [], "remove": []})

    def _tidy(self, tag: str) -> None:
        e = self.tags.get(tag)
        if e is not None and not e["add"] and not e["remove"]:
            del self.tags[tag]

    def add(self, tag: str, items, pack_members=()) -> int:
        """Put items in tag. pack_members: the tag's members in the pack's own data. -> how many joined the tag."""
        pack, e, n = set(pack_members), self._entry(tag), 0
        for i in _unique(items):
            if i in e["remove"]:              # a pack member the user had taken out: put it back
                e["remove"].remove(i)
                n += 1
            elif i not in pack and i not in e["add"]:
                e["add"].append(i)
                n += 1
        self._tidy(tag)
        return n

    def remove(self, tag: str, items, pack_members=()) -> int:
        """Take items out of tag: one the user added is dropped from add, a pack member goes to remove.
        -> how many left the tag."""
        pack, e, n = set(pack_members), self._entry(tag), 0
        for i in _unique(items):
            if i in e["add"]:
                e["add"].remove(i)
                n += 1
            elif i in pack and i not in e["remove"]:
                e["remove"].append(i)
                n += 1
        self._tidy(tag)
        return n

    def revert(self, tag: str) -> bool:
        return self.tags.pop(tag, None) is not None

    def edited(self, tag: str) -> bool:
        return tag in self.tags

    def apply(self, item_tags: dict[str, list[str]]) -> dict[str, list[str]]:
        """A new tag map with the edits applied (item_tags is not changed; edited tags get new lists)."""
        out = dict(item_tags)
        for tag, e in self.tags.items():
            gone = set(e["remove"])
            members = [i for i in item_tags.get(tag, []) if i not in gone]
            have = set(members)
            members += [i for i in e["add"] if i not in have]
            out[tag] = members
        return out
