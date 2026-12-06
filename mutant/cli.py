"""MUTANT command line for a trusted synthetic Gauge project."""

import argparse
import json
import subprocess
import sys
import tempfile
import time
import tomllib
from importlib.metadata import PackageNotFoundError
from pathlib import Path

from .campaign import Exit, exit_for, run_campaign
from .nicegui_plan import discover_labels
from .project import load_project
from .report import REPORT_LIMIT, load_report, render_html
from .workspace import checked_directory, read_member


def _outside(root: Path, path: Path) -> Path:
    if ".." in path.parts:
        raise ValueError("Output paths must not contain traversal components")
    destination = checked_directory(path.parent) / path.name
    if destination.is_relative_to(root) or root.is_relative_to(destination):
        raise ValueError("Write output in a separate path outside the original project")
    return destination


def _save(path: Path, payload: bytes) -> None:
    with path.open("xb") as output:
        output.write(payload)


def _project_flags(command: argparse.ArgumentParser) -> None:
    command.add_argument("--project", required=True, type=Path)
    command.add_argument("--config", default="campaign.toml")


def _execution_flags(command: argparse.ArgumentParser) -> None:
    _project_flags(command)
    command.add_argument("--plan-file", required=True, type=Path)
    command.add_argument("--output-dir", required=True, type=Path)
    command.add_argument("--browser-libs", type=Path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mutant")
    command = parser.add_subparsers(dest="command", required=True)
    plan = command.add_parser("plan", help="plan declared or discovered sites offline")
    _project_flags(plan)
    plan.add_argument(
        "--discover",
        action="store_true",
        help="discover supported and allowlisted mutations",
    )
    plan.add_argument("--output", required=True, type=Path)
    run = command.add_parser("run", help="run a verified, current plan")
    _execution_flags(run)
    replay = command.add_parser(
        "replay", help="run one ID from a verified, current plan"
    )
    _execution_flags(replay)
    replay.add_argument("--mutant", required=True)
    report = command.add_parser("report", help="regenerate HTML from a verified report")
    report.add_argument("--input", required=True, type=Path)
    report.add_argument("--output", required=True, type=Path)
    doctor = command.add_parser(
        "doctor", help="check the declared project and installed runners"
    )
    _project_flags(doctor)
    doctor.add_argument(
        "--discover", action="store_true", help="check a discovery configuration"
    )
    doctor.add_argument("--browser-libs", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "report":
            raw = read_member(args.input.parent, args.input.name, limit=REPORT_LIMIT)
            content = render_html(load_report(raw)).encode()
            _save(checked_directory(args.output.parent) / args.output.name, content)
            return Exit.PASS

        plan_bytes = None
        discover = args.command in {"plan", "doctor"} and args.discover
        if args.command in {"run", "replay"}:
            plan_bytes = read_member(
                args.plan_file.parent, args.plan_file.name, limit=REPORT_LIMIT
            )
            try:
                document = json.loads(plan_bytes)
            except RecursionError as error:
                raise ValueError("Invalid plan JSON structure") from error
            discover = isinstance(document, dict) and "discovery" in document
            if discover and document.get("discovery") == {"backend": "nicegui"}:
                raise ValueError(
                    "Use python -m examples.nicegui_demo to run or replay a NiceGUI plan"
                )
        if args.command == "plan" and discover:
            root = checked_directory(args.project)
            raw = read_member(root, args.config)
            if tomllib.loads(raw.decode("utf-8")).get("backend") == "nicegui":
                payload = discover_labels(root, args.config).plan
                _save(_outside(root, args.output), payload)
                return Exit.PASS
        project = load_project(args.project, args.config, discover=discover)
        if args.command == "plan":
            payload = project.plan_bytes()
            if len(payload) > REPORT_LIMIT:
                raise ValueError("The plan exceeds the supported size")
            _save(_outside(project.root, args.output), payload)
            return Exit.PASS

        if plan_bytes is not None and plan_bytes != project.plan_bytes():
            raise ValueError("The plan is stale or does not match the declared inputs")

        from .native import NativeRunner

        if args.command == "doctor":
            with tempfile.TemporaryDirectory() as work:
                renderer = NativeRunner(project, Path(work), args.browser_libs)
                renderer.prepare(time.monotonic() + 8)
                renderer.check_browser()
            print("The project, Gauge and Chromium match the planned toolchain.")
            return Exit.PASS

        planned = {trial.row.id: trial for trial in project.trials}
        if args.command == "replay":
            if args.mutant not in planned:
                raise ValueError("The requested mutant is absent from the current plan")
            selected = planned[args.mutant]
            arm = selected.row.comparison
            if arm is None:
                planned = {args.mutant: selected}
            else:
                planned = {
                    key: trial
                    for key, trial in planned.items()
                    if trial.row.comparison is not None
                    and trial.row.comparison.id == arm.id
                }
        output = _outside(project.root, args.output_dir)
        output.mkdir()
        try:
            native = NativeRunner(project, output, args.browser_libs)
            result = run_campaign(
                project.fingerprint,
                tuple(trial.row for trial in planned.values()),
                lambda entry, end: native.execute(planned[entry.id], end),
                limits=project.limits,
                prepare=native.prepare,
            )
        finally:
            if not project.originals_intact():
                raise RuntimeError(
                    "The original testware or synthetic application changed"
                )
        _save(output / "report.json", result.json().encode())
        _save(output / "report.html", render_html(result).encode())
        _save(
            output / "evidence.jsonl",
            "".join(json.dumps(row) + "\n" for row in native.evidence).encode(),
        )
        exit_code = exit_for(
            result, project.thresholds if args.command == "run" else {}
        )
        print(f"{result.data()['status']}. Report written to {output}")
        return exit_code
    except (PackageNotFoundError, ModuleNotFoundError):
        print(
            "Install the pinned Gauge Python and Playwright packages.", file=sys.stderr
        )
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(f"MUTANT input or environment error: {error}", file=sys.stderr)
    except KeyboardInterrupt:
        return Exit.INCOMPLETE
    return Exit.INVALID_INPUT


if __name__ == "__main__":
    sys.exit(main())
