"""Run the closed-catalogue mobile acceptance server on loopback."""

import runpy
import sys
from importlib import import_module
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(root))
    install = runpy.run_path(str(root / "tests" / "gap_trial.py"))["install"]
    install()
    import_module("scripts.run_mini_app_local").main()


if __name__ == "__main__":
    main()
