"""Measure branch coverage and independent mutation adequacy of the pure core."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = (
    "browser_boundary",
    "campaign",
    "classifier",
    "extensions",
    "identity",
    "probe",
    "project",
    "report",
    "testware",
    "workspace",
)
PURE_TESTS = (
    "test_campaign.py",
    "test_classifier.py",
    "test_project.py",
    "test_report.py",
    "test_testware.py",
    "test_safety_boundaries.py",
)


def check(output: Path) -> int:
    output = output.absolute()
    output.mkdir()

    def run(cwd: Path, label: str, *argv: str, timeout: int = 330) -> None:
        with (output / (label + ".txt")).open("xb") as stdout:
            subprocess.run(
                [sys.executable, "-m", *argv],
                cwd=cwd,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                stdout=stdout,
                stderr=subprocess.STDOUT,
                timeout=timeout,
                check=True,
            )

    with tempfile.TemporaryDirectory(prefix="mutant-self-assurance-") as directory:
        work = Path(directory)
        shutil.copytree(
            ROOT / "mutant",
            work / "mutant",
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        for fixture in ("inventory", "operators", "next_operators"):
            shutil.copytree(
                ROOT / "examples" / fixture,
                work / "examples" / fixture,
                ignore=shutil.ignore_patterns("__pycache__"),
            )
        (work / "tests").mkdir()
        for name in PURE_TESTS:
            shutil.copyfile(ROOT / "tests" / name, work / "tests" / name)
        modules = [f"mutant/{name}.py" for name in CORE]
        (work / "pyproject.toml").write_text(
            '[tool.mutmut]\nsource_paths = ["mutant"]\n'
            'pytest_add_cli_args_test_selection = ["tests/"]\n'
            'also_copy = ["examples"]\n'
            f"only_mutate = {json.dumps(modules)}\n",
            encoding="utf-8",
        )
        run(
            work,
            "coverage",
            "coverage",
            "run",
            "--branch",
            "--source=mutant",
            "-m",
            "unittest",
            "discover",
            "-s",
            "tests",
        )
        coverage_path = output / "coverage.json"
        run(work, "coverage-export", "coverage", "json", "-o", str(coverage_path))
        # Mutmut's timeout status is evidence, not a counted kill.
        run(work, "mutmut", "mutmut", "run", "--max-children", "2", timeout=600)
        run(work, "mutmut-survivors", "mutmut", "results")
        run(work, "mutmut-export", "mutmut", "export-cicd-stats")
        shutil.copyfile(
            work / "mutants/mutmut-cicd-stats.json", output / "mutation.json"
        )

    coverage = json.loads(coverage_path.read_bytes())["files"]
    stats = [coverage[name]["summary"] for name in modules]
    branches = sum(row["num_branches"] for row in stats)
    covered = sum(row["covered_branches"] for row in stats)
    classifier = coverage["mutant/classifier.py"]["summary"]
    mutation = json.loads((output / "mutation.json").read_bytes())
    ratio = mutation["killed"] / mutation["total"] if mutation["total"] else 0
    print(f"Core branch coverage {covered}/{branches} ({covered / branches:.1%})")
    print(
        f"Classifier branch coverage {classifier['covered_branches']}/{classifier['num_branches']}"
    )
    print(
        f"Independent mutation score {mutation['killed']}/{mutation['total']} ({ratio:.1%})"
    )
    return int(
        covered / branches < 0.9
        or classifier["covered_branches"] / classifier["num_branches"] < 0.95
        or ratio < 0.8
        or mutation["check_was_interrupted_by_user"]
        or mutation["suspicious"]
        or mutation["segfault"]
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    sys.exit(check(parser.parse_args().output))
