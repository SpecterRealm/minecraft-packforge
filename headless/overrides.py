"""Change settings in a run's config files before the server starts: "config/mod-common.toml:section.key=value".

Works on .toml (finds the key under its section, or adds it) and .json (a dotted path into the object).
"""
from __future__ import annotations

import json
import re
from pathlib import Path


def parse_spec(spec: str) -> tuple[str, str, str]:
    path, sep, rest = spec.partition(":")
    key, eq, value = rest.partition("=")
    if not sep or not eq or not key:
        raise ValueError(f"bad setting '{spec}': use path:key=value, e.g. config/x-common.toml:common.tickRate=40")
    return path.strip(), key.strip(), value.strip()


def _toml_value(v: str) -> str:
    if v.lower() in ("true", "false") or re.fullmatch(r"-?\d+(\.\d+)?([eE][-+]?\d+)?", v) or v.startswith(('"', "[", "{")):
        return v
    return json.dumps(v)


def set_toml(text: str, key: str, value: str) -> tuple[str, bool]:
    """Set ``key`` (``section.sub.key`` or just ``key``) in TOML text; adds it under its section when it is not there."""
    *sec, name = key.split(".")
    want = ".".join(sec)
    lines, cur, done = text.split("\n"), "", False
    out = []
    for line in lines:
        m = re.match(r"^\s*\[+([^\]]+)\]+\s*$", line)
        if m:
            cur = m.group(1).strip()
        elif not done and re.match(rf"^\s*{re.escape(name)}\s*=", line) and (not want or cur == want or cur.endswith("." + want)):
            indent = re.match(r"^\s*", line).group(0)
            line, done = f"{indent}{name} = {_toml_value(value)}", True
        out.append(line)
    if done:
        return "\n".join(out), True
    add = (f"\n[{want}]\n" if want else "\n") + f"{name} = {_toml_value(value)}\n"
    return text.rstrip("\n") + "\n" + add, False


def set_json(text: str, key: str, value: str) -> str:
    data = json.loads(text) if text.strip() else {}
    node = data
    *path, last = key.split(".")
    for p in path:
        node = node.setdefault(p, {})
    try:
        node[last] = json.loads(value)
    except ValueError:
        node[last] = value
    return json.dumps(data, indent=2)


def apply(run_dir: Path, specs: list[str]) -> list[str]:
    """Apply every spec under run_dir; returns what was done, one line each."""
    done = []
    for spec in specs:
        path, key, value = parse_spec(spec)
        f = Path(run_dir) / path
        f.parent.mkdir(parents=True, exist_ok=True)
        text = f.read_text(encoding="utf-8") if f.exists() else ""
        if path.endswith(".json"):
            f.write_text(set_json(text, key, value), encoding="utf-8")
            done.append(f"{path}: {key} = {value}")
        else:
            new, found = set_toml(text, key, value)
            f.write_text(new, encoding="utf-8")
            done.append(f"{path}: {key} = {value}" + ("" if found else " (added; it was not in the file)"))
    return done
