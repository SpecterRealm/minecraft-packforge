"""pytest conftest: register tools.cp_analysis as an importable alias for tools/cp-analysis."""
import importlib.util
import sys
import types
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent.parent
_PKG_DIR = Path(__file__).resolve().parent

if "tools" not in sys.modules:
    t = types.ModuleType("tools")
    t.__path__ = [str(_ROOT / "tools")]
    sys.modules["tools"] = t

if "tools.cp_analysis" not in sys.modules:
    spec = importlib.util.spec_from_file_location(
        "tools.cp_analysis",
        _PKG_DIR / "__init__.py",
        submodule_search_locations=[str(_PKG_DIR)],
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules["tools.cp_analysis"] = mod
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
