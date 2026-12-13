"""Where the cp-verdant checkout is, for the pack data and scripts the engine reads but does not own.

The engine lives in Pack Forge; the pack data (milestones, mod assignment, lane map, quest books) and the
FTB Quests chapter reader stay in minecraft-modpack-cp-verdant (PF-4). Same default and override as
server.py: CP_VERDANT_ROOT, else ~/Projects/specterrealm/minecraft-modpack-cp-verdant.
"""
from __future__ import annotations

import os
from pathlib import Path

DEFAULT_ROOT = Path.home() / "Projects" / "specterrealm" / "minecraft-modpack-cp-verdant"


def verdant_root() -> Path:
    return Path(os.environ.get("CP_VERDANT_ROOT") or DEFAULT_ROOT).expanduser()


def quest_scripts_dir() -> Path:
    """cp-verdant packs/liminal/scripts, which holds the FTB Quests chapter reader (quest_layout_lib)."""
    return verdant_root() / "packs" / "liminal" / "scripts"


def has_quest_reader() -> bool:
    return (quest_scripts_dir() / "quest_layout_lib" / "chapter.py").is_file()


def configured() -> bool:
    """True when CP_VERDANT_ROOT is set (tests that need pack data skip otherwise)."""
    return bool(os.environ.get("CP_VERDANT_ROOT"))
