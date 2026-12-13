"""Run the CLI from the repo root: python3 analysis <command> [args] (or python3 -m analysis).

Puts the repo root on sys.path so the folder imports as the package ``analysis``, then calls the CLI.
"""
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from analysis.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
