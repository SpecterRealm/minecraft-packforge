"""Run the CLI from the directory: python3 tools/cp-analysis <command> [args].

The folder name has a hyphen, so it cannot be imported as a package by name; this registers it as
``tools.cp_analysis`` (as conftest.py does for pytest) and calls the CLI.
"""
import importlib.util
import sys
import types
from pathlib import Path

_PKG_DIR = Path(__file__).resolve().parent
_ROOT = _PKG_DIR.parent.parent

if "tools" not in sys.modules:
    t = types.ModuleType("tools")
    t.__path__ = [str(_ROOT / "tools")]
    sys.modules["tools"] = t
spec = importlib.util.spec_from_file_location(
    "tools.cp_analysis", _PKG_DIR / "__init__.py", submodule_search_locations=[str(_PKG_DIR)]
)
mod = importlib.util.module_from_spec(spec)
sys.modules["tools.cp_analysis"] = mod
spec.loader.exec_module(mod)  # type: ignore[union-attr]

from tools.cp_analysis.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
