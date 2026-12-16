"""packforge.toml: the list of packs Pack Forge knows, and where each pack's repo and game instance live.

    [prism]
    root = "~/Library/Application Support/PrismLauncher"     # optional; this is the macOS default

    [workspace]
    root = "workspace"        # where Pack Forge keeps its own data per pack (default: <packforge>/workspace)

    [[pack]]
    name     = "liminal"
    repo     = "~/Projects/specterrealm/minecraft-modpack-cp-verdant"
    path     = "packs/liminal"        # pack folder inside repo (default: packs/<name>)
    instance = "CP-Liminal-Dev"       # Prism instance name ...
    # mc_dir = "/abs/path/to/instance/minecraft"   # ... or the game folder directly
    # importer = "cp-verdant"           # how `repo-import` lays an export into this repo

With no file, packs are discovered from a cp-verdant checkout (CP_VERDANT_ROOT or the default location) and
Prism instances named CP-<Pack>-Dev.
"""
from __future__ import annotations

import json
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_PRISM_ROOT = Path.home() / "Library" / "Application Support" / "PrismLauncher"
DEFAULT_VERDANT_ROOT = Path.home() / "Projects" / "specterrealm" / "minecraft-modpack-cp-verdant"
CONFIG_NAME = "packforge.toml"


class RegistryError(Exception):
    pass


DEFAULT_WORKSPACE = Path(__file__).resolve().parent.parent / "workspace"


@dataclass(frozen=True)
class PackRef:
    """One pack. Everything Pack Forge produces or edits lives in workspace_dir, never in the pack's repo;
    the repo (pack_dir) is only read, until an explicit repo import."""
    name: str
    repo: Path
    pack_dir: Path
    mc_dir: Path | None = None          # the instance's game folder (…/instances/<name>/minecraft)
    instance: str | None = None
    workspace_dir: Path = DEFAULT_WORKSPACE / "unnamed"
    importer: str = "cp-verdant"        # how an export is put into the pack's repo (packexport.ADAPTERS)
    mine: bool = True                   # false: someone else's pack, kept to learn from (mine = false in the registry)

    # Pack Forge's own data
    @property
    def capture_dir(self) -> Path:
        return self.workspace_dir / "capture"

    @property
    def snapshot_path(self) -> Path:
        return self.capture_dir / "current.json"

    @property
    def names_path(self) -> Path:
        return self.capture_dir / "names.json"

    @property
    def textures_dir(self) -> Path:
        return self.capture_dir / "textures"

    @property
    def edits_path(self) -> Path:
        return self.workspace_dir / "edits" / "recipe-edits.json"

    @property
    def tag_edits_path(self) -> Path:
        return self.workspace_dir / "edits" / "tag-edits.json"

    @property
    def milestones_path(self) -> Path:
        return self.workspace_dir / "milestones.json"

    @property
    def quests_dir(self) -> Path:
        return self.workspace_dir / "quests"

    @property
    def export_dir(self) -> Path:
        return self.workspace_dir / "export"

    # The pack repo's copies (read only)
    @property
    def repo_capture_dir(self) -> Path:
        return self.pack_dir / "capture"

    @property
    def repo_quests_dir(self) -> Path:
        return self.pack_dir / "config" / "ftbquests" / "quests"

    @property
    def repo_assets_dir(self) -> Path:
        """Pack-supplied resources (quest backgrounds, chapter icons): kubejs/assets/<ns>/..."""
        return self.pack_dir / "kubejs" / "assets"

    @property
    def repo_snapshot_path(self) -> Path:
        return self.repo_capture_dir / "current.json"

    @property
    def repo_milestones_paths(self) -> list[Path]:
        return [self.pack_dir / "milestones" / f"{self.name}.json",
                self.repo / "tools" / "cp-analysis" / "milestones" / f"{self.name}.json"]

    @property
    def mods_dir(self) -> Path | None:
        return self.mc_dir / "mods" if self.mc_dir else None


@dataclass
class Registry:
    packs: list[PackRef] = field(default_factory=list)
    prism_root: Path = DEFAULT_PRISM_ROOT
    source: str = "discovered"          # path of the config file, or "discovered"
    workspace_root: Path = DEFAULT_WORKSPACE

    def get(self, name: str) -> PackRef:
        for p in self.packs:
            if p.name == name:
                return p
        known = ", ".join(p.name for p in self.packs) or "none"
        raise RegistryError(f"unknown pack '{name}' (known: {known})")


def _path(s: str, base: Path | None = None) -> Path:
    p = Path(os.path.expandvars(s)).expanduser()
    if not p.is_absolute() and base is not None:
        p = base / p
    return p


def _instance_dir(prism_root: Path, instance: str) -> Path:
    return prism_root / "instances" / instance / "minecraft"


def parse(data: dict, base: Path, source: str) -> Registry:
    prism_root = _path(data.get("prism", {}).get("root", str(DEFAULT_PRISM_ROOT)), base)
    ws_root = _path(data["workspace"]["root"], base) if data.get("workspace", {}).get("root") else DEFAULT_WORKSPACE
    packs: list[PackRef] = []
    seen: set[str] = set()
    for i, raw in enumerate(data.get("pack", [])):
        name = raw.get("name")
        repo = raw.get("repo")
        if not name or not repo:
            raise RegistryError(f"{source}: pack #{i + 1} needs both 'name' and 'repo'")
        if name in seen:
            raise RegistryError(f"{source}: duplicate pack '{name}'")
        seen.add(name)
        repo_p = _path(repo, base)
        pack_dir = _path(raw.get("path", f"packs/{name}"), repo_p)
        instance = raw.get("instance")
        if raw.get("mc_dir"):
            mc_dir = _path(raw["mc_dir"], base)
        elif instance:
            mc_dir = _instance_dir(prism_root, instance)
        else:
            mc_dir = None
        packs.append(PackRef(name, repo_p, pack_dir, mc_dir, instance, ws_root / name,
                             raw.get("importer", "cp-verdant"), bool(raw.get("mine", True))))
    return Registry(packs, prism_root, source, ws_root)


def discover(verdant_root: Path | None = None, prism_root: Path | None = None,
             workspace_root: Path | None = None) -> Registry:
    """Packs under <repo>/packs/* that have a pack.toml; instance guessed as CP-<Pack>-Dev if it exists."""
    repo = verdant_root or _path(os.environ.get("CP_VERDANT_ROOT", str(DEFAULT_VERDANT_ROOT)))
    prism = prism_root or DEFAULT_PRISM_ROOT
    ws = workspace_root or DEFAULT_WORKSPACE
    packs: list[PackRef] = []
    packs_dir = repo / "packs"
    if packs_dir.is_dir():
        for d in sorted(packs_dir.iterdir()):
            if not (d / "pack.toml").is_file():
                continue
            guess = f"CP-{d.name.title()}-Dev"
            mc = _instance_dir(prism, guess)
            packs.append(PackRef(d.name, repo, d, mc if mc.is_dir() else None,
                                 guess if mc.is_dir() else None, ws / d.name))
    return Registry(packs, prism, "discovered", ws)


def find_config(explicit: str | None = None) -> Path | None:
    if explicit:
        p = _path(explicit)
        if not p.is_file():
            raise RegistryError(f"config not found: {p}")
        return p
    for cand in (os.environ.get("PACKFORGE_CONFIG"),
                 Path.cwd() / CONFIG_NAME,
                 Path(__file__).resolve().parent.parent / CONFIG_NAME,
                 Path.home() / ".config" / "packforge" / CONFIG_NAME):
        if cand and _path(str(cand)).is_file():
            return _path(str(cand))
    return None


def load_registry(config: str | None = None, verdant_root: Path | None = None) -> Registry:
    """Config file if there is one; otherwise discovery. An explicit verdant_root forces discovery there."""
    path = None if verdant_root else find_config(config)
    if path is None:
        return discover(verdant_root)
    try:
        data = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as e:
        raise RegistryError(f"{path}: {e}") from e
    return parse(data, path.parent, str(path))


def _has_tag_edits(path: Path) -> bool:
    """True when the tag-edits file holds at least one tag with an add or a remove (a file can be left empty by reverts)."""
    if not path.is_file():
        return False
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return False
    tags = data.get("tags", {}) if isinstance(data, dict) else {}
    return any(isinstance(e, dict) and (e.get("add") or e.get("remove")) for e in tags.values())


def pack_status(p: PackRef) -> dict:
    """Cheap facts for a picker or `instances` listing; never reads the snapshot itself."""
    snap = p.snapshot_path
    mods = p.mods_dir
    return {
        "name": p.name,
        "repo": str(p.repo),
        "pack_dir": str(p.pack_dir),
        "pack_exists": p.pack_dir.is_dir(),
        "instance": p.instance,
        "mc_dir": str(p.mc_dir) if p.mc_dir else None,
        "instance_exists": bool(p.mc_dir and p.mc_dir.is_dir()),
        "mod_jars": len(list(mods.glob("*.jar"))) if mods and mods.is_dir() else 0,
        "workspace_dir": str(p.workspace_dir),
        "has_snapshot": snap.is_file(),
        "has_repo_snapshot": p.repo_snapshot_path.is_file(),
        "snapshot_mtime": snap.stat().st_mtime if snap.is_file() else None,
        "has_edits": p.edits_path.is_file() or _has_tag_edits(p.tag_edits_path),
        "has_quests": p.quests_dir.is_dir() or p.repo_quests_dir.is_dir(),
        "has_names": p.names_path.is_file(),
        "has_textures": p.textures_dir.is_dir(),
    }
