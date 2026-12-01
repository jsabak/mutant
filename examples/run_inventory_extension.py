"""Use the local Python extension contract with the synthetic inventory."""

import argparse
import sys
from pathlib import Path

from mutant.campaign import exit_for, run_campaign
from mutant.extensions import ArgumentOperator, OperatorRegistry
from mutant.native import NativeRunner
from mutant.project import load_project
from mutant.workspace import checked_directory


def increment(current: str) -> str:
    return str(int(current) + 1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--browser-libs", type=Path)
    args = parser.parse_args()
    registry = OperatorRegistry()
    registry.register(ArgumentOperator("inventory.increment", 1, increment))
    project = load_project(args.project, "extension.toml", extensions=registry)
    output = checked_directory(args.output.parent) / args.output.name
    if output.is_relative_to(project.root):
        raise ValueError("Use an output directory outside the example project")
    output.mkdir()
    runner = NativeRunner(project, output, args.browser_libs)
    (trial,) = project.trials
    try:
        report = run_campaign(
            project.fingerprint,
            (trial.row,),
            lambda row, end: runner.execute(trial, end),
            limits=project.limits,
            prepare=runner.prepare,
        )
    finally:
        if not project.originals_intact():
            raise RuntimeError("The original inventory project changed")
    with (output / "report.json").open("xb") as file:
        file.write(report.json().encode())
    return exit_for(report, {})


if __name__ == "__main__":
    sys.exit(main())
