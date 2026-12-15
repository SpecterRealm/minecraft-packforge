"""What a server log says about a run: start-up time, warnings and errors (per mod where the line names one), recipe parse failures."""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

LINE = re.compile(r"^\[[^\]]+\] \[([^/\]]+)/(INFO|WARN|ERROR|FATAL|DEBUG)\] \[([^\]]*)\]: (.*)$")
DONE = re.compile(r"Done \(([\d.]+)s\)!")
RECIPE = re.compile(r"(?:Parsing error loading recipe|Couldn't parse (?:data file|element) (?:recipe)?)\s*[:']?\s*([a-z0-9_.-]+):", re.I)
RLOC = re.compile(r"\b([a-z0-9_.-]+):[a-z0-9_./-]+")
# noise every run has: not a finding
BENIGN = ("SERVER IS RUNNING IN OFFLINE", "will make no attempt to authenticate", "makes the game possible to play without",
          "To change this, set \"online-mode\"", "LanServerPinger", "uses unexpected schema")


def owner(logger: str, msg: str, mods: set) -> str:
    """The mod a line is about: the logger's prefix when it is a mod, else the first resource-location namespace that is one."""
    head = logger.split("/", 1)[0]
    if head in mods and head not in ("minecraft", "neoforge"):
        return head
    for m in RLOC.finditer(msg):                     # the game's own loggers report on a mod's data: blame the data's namespace
        if m.group(1) in mods and m.group(1) not in ("minecraft", "neoforge"):
            return m.group(1)
    return head if head in mods else ""


def analyze(log: Path, mods: set | None = None, samples: int = 8) -> dict:
    """{startup_s, warnings, errors, recipe_errors, by_mod: {mod: {warnings, errors}}, samples: [lines]}; {} when there is no log."""
    try:
        text = Path(log).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    mods = mods or set()
    out = {"startup_s": None, "warnings": 0, "errors": 0, "recipe_errors": Counter(), "by_mod": {}, "samples": []}
    for line in text.splitlines():
        d = DONE.search(line)
        if d:
            out["startup_s"] = float(d.group(1))
        m = LINE.match(line)
        if not m or m.group(2) not in ("WARN", "ERROR", "FATAL"):
            continue
        level, logger, msg = m.group(2), m.group(3), m.group(4)
        if any(b in msg or b in logger for b in BENIGN):
            continue
        key = "errors" if level != "WARN" else "warnings"
        out[key] += 1
        who = owner(logger, msg, mods)
        if who:
            out["by_mod"].setdefault(who, {"warnings": 0, "errors": 0})[key] += 1
        r = RECIPE.search(msg)
        if r:
            out["recipe_errors"][r.group(1)] += 1
        if level != "WARN" and len(out["samples"]) < samples:
            out["samples"].append(msg[:200])
    out["recipe_errors"] = dict(out["recipe_errors"])
    return out


RECIPE_ERR = re.compile(r"Parsing error loading recipe ([a-z0-9_.-]+:[^\s:]+): (.*)")
KUBE_ERR = re.compile(r"Failed to parse recipe '([a-z0-9_.-]+:[^'\[]+)(?:\[[^\]]*\])?'.*?: (.*)")
DIGITS = re.compile(r"\d+")


def issues(log: Path, mods: set, max_other: int = 400) -> dict:
    """The problems a game or server log reports, for a page to list: recipes that failed to load (the game's own parser and KubeJS
    both log them, merged by recipe id) and other warnings and errors grouped by mod and message with a count."""
    try:
        text = Path(log).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {"has_data": False, "recipes": [], "other": [], "counts": {}}
    recipes: dict[str, dict] = {}
    other: dict[tuple, dict] = {}
    for line in text.splitlines():
        m = LINE.match(line)
        if not m or m.group(2) not in ("WARN", "ERROR", "FATAL"):
            continue
        level, logger, msg = m.group(2), m.group(3), m.group(4)
        if any(b in msg or b in logger for b in BENIGN):
            continue
        r = RECIPE_ERR.search(msg)
        k = KUBE_ERR.search(msg) if not r else None
        if r or k:
            rid, why = (r or k).group(1), (r or k).group(2)
            e = recipes.setdefault(rid, {"id": rid, "mod": rid.split(":", 1)[0], "message": why[:240], "sources": []})
            src = "game" if r else "kubejs"
            if src not in e["sources"]:
                e["sources"].append(src)
            continue
        who = owner(logger, msg, mods) or logger.split("/", 1)[0].split(".")[-1][:40]
        norm = DIGITS.sub("N", msg)[:160]
        e = other.setdefault((level, who, norm), {"level": "error" if level != "WARN" else "warning", "mod": who, "message": msg[:240], "count": 0})
        e["count"] += 1
    rows = sorted(other.values(), key=lambda e: (e["level"] != "error", -e["count"]))
    rec = sorted(recipes.values(), key=lambda e: (e["mod"], e["id"]))
    return {"has_data": True, "recipes": rec, "other": rows[:max_other],
            "counts": {"recipes": sum(1 for e in rec if "game" in e["sources"]), "kubejs": sum(1 for e in rec if "game" not in e["sources"]), "recipes_all": len(rec), "errors": sum(1 for e in rows if e["level"] == "error"), "warnings": sum(1 for e in rows if e["level"] == "warning")}}
