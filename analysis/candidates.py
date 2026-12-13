"""Candidate mods: database rows that are not in the pack, ranked by the grid cells they could fill.

Reads the mod database (a Markdown file of tables, the old docs/master-mod-database.md), the pack's
mods folder, the tier x lane grid and the mod assignment. Optional: checks CurseForge (through
`packwiz curseforge add` in a scratch pack, which uses packwiz's own API access) and Modrinth for a
build matching the pack's Minecraft version and loader.
"""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore[no-redef]

CANDIDATE_MARKS = ("🔄", "📋")  # planned, optional
PACK_COLUMNS = ("P1", "P2", "P3")  # LTM was cancelled; its column is history
NOT_CHECKED = "not checked"
MODRINTH_API = "https://api.modrinth.com/v2"
USER_AGENT = "colony-protocol-pack-tools/1.0 (candidate availability check)"


def norm(s: str) -> str:
    """Lowercase letters and digits only, so 'Create: Deco' and 'create-deco' compare equal."""
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _slug_from_url(url: str) -> str | None:
    m = re.search(r"/mc-mods/([a-z0-9._-]+)", url)
    return m.group(1) if m else None


def parse_database(text: str) -> list[dict[str, Any]]:
    """One dict per mod row: name, slug (CurseForge URL), section, packs (column -> mark), verdict, note."""
    rows: list[dict[str, Any]] = []
    heading = ""
    parent = ""
    header: list[str] | None = None
    for line in text.splitlines():
        if line.startswith("## "):
            parent = heading = line[3:].strip()
            header = None
        elif line.startswith("### "):
            heading = line[4:].strip()
            header = None
        elif line.startswith("|"):
            cells = _cells(line)
            if cells and cells[0] == "Mod":
                header = cells
                continue
            if header is None or set(cells[0]) <= set("-: "):
                continue
            row = dict(zip(header, cells))
            note = row.get("Notes") or row.get("Reason") or row.get("Why Evaluate") or ""
            rows.append({
                "name": re.sub(r"[*`]", "", row["Mod"]),
                "slug": _slug_from_url(row.get("CurseForge", "")),
                "section": heading,
                "parent_section": parent,
                "packs": {c: row[c] for c in PACK_COLUMNS if c in row},
                "verdict": row.get("Verdict", ""),
                "pending": "Why Evaluate" in header,
                "category": row.get("Category", ""),
                "target": row.get("Target Pack", ""),
                "note": note,
            })
        elif line.strip() == "":
            continue
        else:
            header = None
    return rows


def is_candidate_row(r: dict[str, Any]) -> bool:
    """A mod the database wants for some pack, or an entry still pending evaluation."""
    if r["verdict"].lstrip().startswith("❌"):
        return False
    if r["pending"]:
        return True
    marks = list(r["packs"].values())
    return any(m.startswith(CANDIDATE_MARKS) for m in marks)


def installed_keys(mods_dir: str | Path, assignment: dict[str, Any] | None = None) -> set[str]:
    """Normalized names a pack mod can be known by: file stem, display name and mod ids."""
    keys: set[str] = set()
    for p in Path(mods_dir).glob("*.pw.toml"):
        stem = p.name[: -len(".pw.toml")]
        keys.add(norm(stem))
        m = re.search(r'^name\s*=\s*"(.*)"', p.read_text(encoding="utf-8"), re.M)
        if m:
            keys.add(norm(m.group(1)))
        info = (assignment or {}).get("mods", {}).get(stem, {})
        if info.get("name"):
            keys.add(norm(info["name"]))
        keys.update(norm(i) for i in info.get("ids", []))
    return keys


def lane_for(row: dict[str, Any], lane_map: list[dict[str, str]]) -> str | None:
    """First lane-map rule whose regex matches the section, the parent section or the category."""
    for rule in lane_map:
        rx = re.compile(rule["match"], re.I)
        if any(rx.search(t) for t in (row["section"], row["parent_section"], row["category"]) if t):
            return rule["lane"]
    return None


def flagged_lanes(coverage_report: dict[str, Any], pack: str) -> dict[str, list[dict[str, Any]]]:
    """Empty and thin cells of one pack's grid, grouped by lane."""
    out: dict[str, list[dict[str, Any]]] = {}
    for f in coverage_report["flags"]:
        if f["pack"] == pack:
            out.setdefault(f["lane"], []).append(f)
    return out


def rank_score(cells: list[dict[str, Any]]) -> int:
    """An EMPTY cell counts 2, a THIN cell 1."""
    return sum(2 if c["status"] == "empty" else 1 for c in cells)


def build_report(
    rows: list[dict[str, Any]],
    installed: set[str],
    lane_map: list[dict[str, str]],
    flagged: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Candidates not installed, those that would fill an empty or thin cell first."""
    out = []
    seen: set[str] = set()
    for r in rows:
        if not is_candidate_row(r):
            continue
        keys = {norm(r["name"])} | ({norm(r["slug"])} if r["slug"] else set())
        if keys & installed or keys & seen:
            continue
        seen |= keys
        lane = lane_for(r, lane_map)
        cells = flagged.get(lane, []) if lane else []
        out.append({
            "name": r["name"],
            "slug": r["slug"],
            "section": r["section"],
            "lane": lane,
            "fills": [f"T{c['tier']} {c['tier_name']} {c['status'].upper()}" for c in cells],
            "score": rank_score(cells),
            "packs": r["packs"],
            "note": r["note"],
            "curseforge": {"status": NOT_CHECKED},
        })
    out.sort(key=lambda c: (-c["score"], c["lane"] is None, c["name"].lower()))
    return out


Fetch = Callable[[str], Any]


def http_fetch(url: str) -> Any:
    """GET a JSON document; returns None on a 404."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def modrinth_check(cand: dict[str, Any], fetch: Fetch, game_version: str = "1.21.1", loader: str = "neoforge") -> dict[str, Any]:
    """Look the candidate up on Modrinth by its CurseForge slug, then by name, and ask for a build."""
    slug = cand["slug"]
    project = fetch(f"{MODRINTH_API}/project/{urllib.parse.quote(slug)}") if slug else None
    if project is None:
        q = urllib.parse.quote(cand["name"])
        hits = (fetch(f"{MODRINTH_API}/search?query={q}&limit=5&facets=%5B%5B%22project_type%3Amod%22%5D%5D") or {}).get("hits", [])
        match = next((h for h in hits if norm(h["title"]) == norm(cand["name"]) or norm(h["slug"]) == norm(slug or "")), None)
        if match is None:
            return {"status": "no-project", "detail": "no Modrinth project with this name or slug"}
        project = {"slug": match["slug"], "title": match["title"]}
    gv = urllib.parse.quote(json.dumps([game_version]))
    ld = urllib.parse.quote(json.dumps([loader]))
    versions = fetch(f"{MODRINTH_API}/project/{urllib.parse.quote(project['slug'])}/version?game_versions={gv}&loaders={ld}") or []
    if not versions:
        return {"status": "no-build", "project": project["slug"], "detail": f"no {game_version} {loader} build on Modrinth"}
    newest = max(versions, key=lambda v: v.get("date_published", ""))
    return {"status": "available", "project": project["slug"], "detail": newest.get("version_number", ""), "published": newest.get("date_published", "")}


Run = Callable[[list[str], Path], "subprocess.CompletedProcess[str]"]

_CF_ADDED = re.compile(r'^Project "(?P<title>.+)" successfully added! \((?P<file>[^)]+)\)$', re.M)
_CF_NO_BUILD = "not available for the configured Minecraft version"
_CF_NO_PROJECT = "No projects found"


def pack_versions(pack_toml: str | Path) -> dict[str, Any]:
    """The [versions] table and acceptable game versions of a packwiz pack.toml."""
    data = tomllib.loads(Path(pack_toml).read_text(encoding="utf-8"))
    return {"versions": data.get("versions", {}), "acceptable": data.get("options", {}).get("acceptable-game-versions", [])}


def _scratch_pack(root: Path, pv: dict[str, Any]) -> None:
    lines = ['name = "candidate-check"', 'pack-format = "packwiz:1.1.0"', "", "[index]", 'file = "index.toml"',
             'hash-format = "sha256"', 'hash = ""', "", "[versions]"]
    lines += [f"{k} = {json.dumps(v)}" for k, v in pv["versions"].items()]
    if pv["acceptable"]:
        lines += ["", "[options]", f"acceptable-game-versions = {json.dumps(pv['acceptable'])}"]
    (root / "pack.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (root / "index.toml").write_text('hash-format = "sha256"\n', encoding="utf-8")


def subprocess_run(cmd: list[str], cwd: Path) -> "subprocess.CompletedProcess[str]":
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=120, check=False)


def curseforge_check(cand: dict[str, Any], pv: dict[str, Any], run: Run, packwiz: str = "packwiz") -> dict[str, Any]:
    """Run `packwiz curseforge add <slug>` in an empty scratch pack with the pack's versions and read the result.

    Each candidate gets its own scratch pack, so one mod's dependencies never count as another's.
    """
    slug = cand["slug"]
    if not slug:
        return {"status": NOT_CHECKED, "detail": "no CurseForge slug in the database"}
    with tempfile.TemporaryDirectory(prefix="cp-candidate-") as d:
        root = Path(d)
        _scratch_pack(root, pv)
        res = run([packwiz, "-y", "curseforge", "add", slug], root)
        out = (res.stdout or "") + (res.stderr or "")
        added = _CF_ADDED.search(out)
        if res.returncode == 0 and added:
            filename = added.group("file")
            file_id = None
            for t in (root / "mods").glob("*.pw.toml"):
                meta = tomllib.loads(t.read_text(encoding="utf-8"))
                if meta.get("filename") == filename:
                    file_id = meta.get("update", {}).get("curseforge", {}).get("file-id")
            return {"status": "available", "project": added.group("title"), "detail": filename, "file_id": file_id}
    if _CF_NO_BUILD in out:
        return {"status": "no-build", "detail": "no file for the pack's Minecraft version and loader on CurseForge"}
    if _CF_NO_PROJECT in out:
        return {"status": "no-project", "detail": f"no CurseForge project for slug {slug}"}
    last = next((ln for ln in reversed(out.strip().splitlines()) if ln.strip()), f"exit {res.returncode}")
    return {"status": "error", "detail": last.strip()}
