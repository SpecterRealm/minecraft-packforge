"""Upgrade check from Modrinth: for each jar in a pack, does a build exist for a newer Minecraft version?

Only metadata is fetched (no jars). Jars are matched to Modrinth by their SHA-1, so no name guessing. A jar that Modrinth
does not know (CurseForge-only, or repackaged) is listed as unknown, not as lost."""
from __future__ import annotations

import hashlib
import json
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

API = "https://api.modrinth.com/v2"
UA = "packforge/0.1 (modpack planning tool)"


def _call(path: str, body: dict | None = None):
    req = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"User-Agent": UA, "Content-Type": "application/json"}, method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def _vkey(v: str) -> tuple:
    return tuple(int(x) if x.isdigit() else 0 for x in v.split("."))


def sha1(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def newer_releases(current: str, tags: list[dict]) -> list[str]:
    """Release versions after ``current``, oldest first."""
    return sorted({t["version"] for t in tags if t.get("version_type") == "release" and _vkey(t["version"]) > _vkey(current)}, key=_vkey)


def describe(jars: dict[str, Path]) -> dict[str, dict]:
    """Look jars up on Modrinth by SHA-1 (metadata only): {key: {title, description, url, source}} for the ones Modrinth knows."""
    hashes = {k: sha1(p) for k, p in jars.items()}
    known = _call("/version_files", {"hashes": list(hashes.values()), "algorithm": "sha1"}) if hashes else {}
    pids = sorted({v["project_id"] for v in known.values() if v.get("project_id")})
    projects = {p["id"]: p for p in (_call("/projects?ids=" + urllib.parse.quote(json.dumps(pids))) if pids else [])}
    out = {}
    for k, h in hashes.items():
        p = projects.get((known.get(h) or {}).get("project_id"))
        if p:
            out[k] = {"title": p.get("title", ""), "description": p.get("description", ""), "url": f"https://modrinth.com/mod/{p.get('slug') or p['id']}",
                      "source": p.get("source_url") or ""}
    return out


def check(mods_dir: Path, mods_by_jar: dict[str, list[str]], current: str, loader: str = "neoforge") -> dict:
    """{checked, current, loader, jars: {jar: {mods, hash, project, version}}, targets: {mc: {jar: version_number}},
    updates: {jar: newer version_number on the current Minecraft}}."""
    hashes = {j: sha1(Path(mods_dir) / j) for j in mods_by_jar}
    known = _call("/version_files", {"hashes": list(hashes.values()), "algorithm": "sha1"})
    targets = newer_releases(current, _call("/tag/game_version"))
    out = {"checked": date.today().isoformat(), "current": current, "loader": loader, "targets": {},
           "jars": {j: {"mods": mods_by_jar[j], "hash": h, "project": (known.get(h) or {}).get("project_id"),
                        "version": (known.get(h) or {}).get("version_number")} for j, h in hashes.items()}}
    on = [h for j, h in hashes.items() if h in known]
    back = {h: j for j, h in hashes.items()}
    # updates on the pack's own Minecraft version: the newest build when it is not the jar the pack has
    got = _call("/version_files/update", {"hashes": on, "algorithm": "sha1", "loaders": [loader], "game_versions": [current]}) if on else {}
    out["updates"] = {back[h]: v.get("version_number") for h, v in got.items() if v.get("id") != (known.get(h) or {}).get("id")}
    for mc in targets:
        got = _call("/version_files/update", {"hashes": on, "algorithm": "sha1", "loaders": [loader], "game_versions": [mc]})
        out["targets"][mc] = {back[h]: v.get("version_number") for h, v in got.items()}
    return out
