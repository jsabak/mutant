"""Run the development gate with the current virtual environment."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("mutant", "scripts", "research", "tests")
ALL_SOURCES = (*SOURCES, "examples")
COMMANDS = (
    ("pip", "check"),
    ("ruff", "check", *ALL_SOURCES),
    ("ruff", "format", "--check", *ALL_SOURCES),
    ("mypy", *SOURCES),
    ("mypy", "examples"),
    ("compileall", "-q", *ALL_SOURCES),
    ("unittest", "discover", "-s", "scripts", "-v"),
    ("unittest", "discover", "-s", "tests", "-v"),
)


def main() -> int:
    for args in COMMANDS:
        print(f"+ python -m {' '.join(args)}", flush=True)
        result = subprocess.run(
            [sys.executable, "-m", *args], cwd=ROOT, timeout=120, check=False
        )
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
