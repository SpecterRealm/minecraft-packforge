"""An FTB Quests book on disk (config/ftbquests/quests) -> groups, chapters, quests ready for display."""
from __future__ import annotations

from pathlib import Path

from .snbt import SnbtError, loads

DEFAULT_SHAPE = "circle"


def _num(v, default=0.0) -> float:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else default


class Book:
    def __init__(self, quests_dir: Path, overrides: dict[str, str] | None = None, gone: set[str] | None = None):
        """overrides: {path under quests_dir: text} read in place of the file (a draft laid over the live book);
        gone: paths under quests_dir the draft deletes, left out."""
        self.dir = quests_dir
        self.overrides = overrides or {}
        self.gone = gone or set()
        self.errors: list[str] = []
        self.lang: dict[str, object] = {}
        self.group_order: list[str] = []
        self.chapters: dict[str, dict] = {}
        self._load()

    def _read(self, path: Path):
        try:
            rel = path.relative_to(self.dir).as_posix()
            return loads(self.overrides[rel] if rel in self.overrides else path.read_text(encoding="utf-8"))
        except (OSError, SnbtError) as e:
            self.errors.append(f"{path.name}: {e}")
            return None

    def _load(self):
        lang = self._read(self.dir / "lang" / "en_us.snbt")
        if isinstance(lang, dict):
            self.lang = lang
        groups = self._read(self.dir / "chapter_groups.snbt") or {}
        self.group_order = [g["id"] for g in groups.get("chapter_groups", []) if isinstance(g, dict) and "id" in g]
        self.group_titles = {g["id"]: g["title"] for g in groups.get("chapter_groups", []) if isinstance(g, dict) and "id" in g and g.get("title")}
        made = [self.dir / rel for rel in self.overrides if rel.startswith("chapters/")]   # chapters made in the draft
        for path in sorted(set((self.dir / "chapters").glob("*.snbt")) | set(made)):
            if path.relative_to(self.dir).as_posix() in self.gone:
                continue
            ch = self._read(path)
            if isinstance(ch, dict) and "id" in ch:
                ch.setdefault("filename", path.stem)
                self.chapters[ch["id"]] = ch

    # -- text ---------------------------------------------------------------

    def _text(self, key: str, inline=None):
        v = self.lang.get(key)
        return v if v is not None else inline

    def _lines(self, v) -> list[str]:
        if isinstance(v, list):
            return [str(x) for x in v]
        return [str(v)] if v else []

    # -- listing ------------------------------------------------------------

    def tree(self) -> dict:
        """{'groups': [{id, title, chapters: [...]}], 'errors': [...]}; chapters without a known group go last.
        Empty groups are listed too: an empty group or chapter is something to fix before shipping."""
        def brief(c: dict) -> dict:
            return {"id": c["id"], "filename": c["filename"], "order": c.get("order_index", 0),
                    "title": self._text(f"chapter.{c['id']}.title", c.get("title")) or c["filename"],
                    "icon": self._icon(c.get("icon")), "quest_count": len(c.get("quests", []))}

        by_group: dict[str, list[dict]] = {}
        for c in self.chapters.values():
            by_group.setdefault(c.get("group", ""), []).append(brief(c))
        ids = list(self.group_order) + [g for g in by_group if g not in self.group_order]
        groups = []
        for gid in ids:
            title = self._text(f"chapter_group.{gid}.title", self.group_titles.get(gid)) or ("Chapters" if not gid else gid)
            groups.append({"id": gid, "title": title,
                           "chapters": sorted(by_group.get(gid, []), key=lambda x: (x["order"], x["filename"]))})
        return {"groups": groups, "errors": self.errors}

    @staticmethod
    def _icon(icon) -> dict | None:
        if not isinstance(icon, dict):
            return {"item": icon} if isinstance(icon, str) else None
        comps = icon.get("components") or {}
        custom = comps.get("ftbquests:icon") if isinstance(comps, dict) else None
        if custom:
            return {"image": custom}
        return {"item": icon.get("id")} if icon.get("id") else None

    # -- one chapter --------------------------------------------------------

    def chapter(self, chapter_id: str) -> dict | None:
        c = self.chapters.get(chapter_id)
        if c is None:
            return None
        default_shape = c.get("default_quest_shape") or DEFAULT_SHAPE
        quests = []
        for q in c.get("quests", []):
            if not isinstance(q, dict) or "id" not in q:
                continue
            qid = q["id"]
            tasks = [self._task(t) for t in q.get("tasks", []) if isinstance(t, dict)]
            rewards = [self._reward(r) for r in q.get("rewards", []) if isinstance(r, dict)]
            quests.append({
                "id": qid,
                "x": _num(q.get("x")), "y": _num(q.get("y")), "size": _num(q.get("size"), 1.0) or 1.0,
                "shape": q.get("shape") or default_shape,
                "icon": self._icon(q.get("icon")),
                "title": self._text(f"quest.{qid}.title", q.get("title")),
                "subtitle": self._text(f"quest.{qid}.quest_subtitle", q.get("subtitle")),
                "description": self._lines(self._text(f"quest.{qid}.quest_desc", q.get("description"))),
                "optional": bool(q.get("optional")),
                "hidden": bool(q.get("hide")),
                "dependencies": [d for d in q.get("dependencies", []) if isinstance(d, str)],
                "dependency_requirement": q.get("dependency_requirement"),
                "min_required_dependencies": q.get("min_required_dependencies"),
                "tasks": tasks, "rewards": rewards,
            })
        return {
            "id": c["id"], "filename": c["filename"],
            "title": self._text(f"chapter.{c['id']}.title", c.get("title")) or c["filename"],
            "group": c.get("group", ""),
            "icon": self._icon(c.get("icon")),
            "progression_mode": c.get("progression_mode"),
            "hide_dependency_lines": bool(c.get("default_hide_dependency_lines")),
            "autofocus_id": c.get("autofocus_id"),
            "images": [{"image": i.get("image"), "x": _num(i.get("x")), "y": _num(i.get("y")),
                        "width": _num(i.get("width")), "height": _num(i.get("height")),
                        "rotation": _num(i.get("rotation")), "order": _num(i.get("order"))}
                       for i in c.get("images", []) if isinstance(i, dict) and i.get("image")],
            "quest_links": c.get("quest_links", []),
            "quests": quests,
        }

    def _task(self, t: dict) -> dict:
        tid = t.get("id", "")
        out = {"id": tid, "type": t.get("type", "?"), "title": self._text(f"task.{tid}.title", t.get("title"))}
        item = t.get("item")
        if isinstance(item, dict):
            out["item"] = item.get("id")
            out["item_count"] = t.get("count", item.get("count", 1))
            flt = (item.get("components") or {}).get("ftbfiltersystem:filter")
            if isinstance(flt, str):
                out["filter"] = flt
        elif isinstance(item, str):
            out["item"], out["item_count"] = item, t.get("count", 1)
        for k in ("advancement", "stat", "value", "entity", "dimension", "biome", "structure", "block"):
            if k in t:
                out[k] = t[k]
        return out

    def _reward(self, r: dict) -> dict:
        rid = r.get("id", "")
        out = {"id": rid, "type": r.get("type", "?"), "title": self._text(f"reward.{rid}.title", r.get("title"))}
        item = r.get("item")
        if isinstance(item, dict):
            out["item"] = item.get("id")
            out["item_count"] = r.get("count", item.get("count", 1))
        elif isinstance(item, str):
            out["item"], out["item_count"] = item, r.get("count", 1)
        for k in ("xp", "xp_levels", "table_id", "command"):
            if k in r:
                out[k] = r[k]
        return out
