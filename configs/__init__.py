"""Every setting in the pack's TOML config files (from the game mod's configs.json): key, value, default, range and the mod's own
comment. Answers "what can be tuned without a script", and which settings differ from their default."""
from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

KEY = re.compile(r"^\s*([A-Za-z0-9_.\-\"']+)\s*=\s*(.*?)\s*$")
SECTION = re.compile(r"^\s*\[+([^\]]+)\]+\s*$")
SUFFIX = re.compile(r"[-_.](common|server|client|startup|general|config|configs|settings)(-\d+)?$", re.I)


def _value(text: str):
    try:
        return tomllib.loads("v = " + text)["v"]
    except (tomllib.TOMLDecodeError, ValueError):
        return text


def _same(a, b) -> bool:
    norm = lambda x: str(x).strip().strip('"').strip("'").lower().replace("_", "")
    try:
        return float(norm(a)) == float(norm(b))
    except ValueError:
        return norm(a) == norm(b)


def parse_toml(text: str) -> list[dict]:
    """[{section, key, value, default, range, comment}] in file order. The comment lines above a key belong to it."""
    out, comment, section = [], [], ""
    for line in text.splitlines():
        s = line.strip()
        if not s:
            comment = []
            continue
        if s.startswith("#"):
            comment.append(s.lstrip("#").strip())
            continue
        m = SECTION.match(line)
        if m:
            section, comment = m.group(1).strip(), []
            continue
        m = KEY.match(line)
        if not m:
            continue
        key, raw = m.group(1).strip("\"'"), m.group(2)
        default = rng = None
        body = []
        for c in comment:
            if c.lower().startswith("default:"):
                default = c.split(":", 1)[1].strip()
            elif c.lower().startswith(("range:", "allowed values:")):
                rng = c.split(":", 1)[1].strip()
            elif c and c != ".":
                body.append(c)
        val = _value(raw)
        out.append({"section": section, "key": key, "value": val if isinstance(val, (int, float, bool, str)) else json.dumps(val),
                    "default": default, "range": rng, "comment": " ".join(body),
                    "changed": default is not None and not _same(val if isinstance(val, (int, float, bool, str)) else json.dumps(val), default)})
        comment = []
    return out


def guess_mod(path: str, mod_ids: set) -> str:
    name = Path(path).name
    base = re.sub(r"\.toml$", "", name)
    base = SUFFIX.sub("", base)
    low = base.lower().replace("-", "_")
    if low in mod_ids:
        return low
    best = ""
    for mid in mod_ids:
        if (low.startswith(mid) or low.replace("_", "") .startswith(mid.replace("_", ""))) and len(mid) > len(best) and len(mid) >= 3:
            best = mid
    return best or low


def load(path: Path, mod_ids: set | None = None) -> list[dict]:
    """All settings from every .toml in configs.json, each with file, mod and where it lives (config or defaultconfigs)."""
    try:
        files = json.loads(Path(path).read_text(encoding="utf-8")).get("data", {}).get("files", {})
    except (OSError, ValueError):
        return []
    rows = []
    for fpath, text in sorted(files.items()):
        if not fpath.endswith(".toml"):
            continue
        mod = guess_mod(fpath, mod_ids or set())
        where = fpath.split("/", 1)[0]
        for r in parse_toml(text):
            rows.append({**r, "file": fpath, "mod": mod, "where": where})
    return rows
