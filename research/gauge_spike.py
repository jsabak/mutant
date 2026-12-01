"""S1–S3: isolate fixed Gauge inputs and compare real runner evidence."""

import ast
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path
from typing import Any

import libcst as cst

FIXTURE = Path(__file__).resolve().with_name("checkout")
QUALITY = FIXTURE.parents[1] / ".quality"
SPEC = Path("specs/checkout.spec")
STEPS = Path("step_impl/checkout.py")
EFFECTIVE = "Effective total oracle"


class RemoveCheckoutRead(cst.CSTTransformer):
    def leave_FunctionDef(
        self, original_node: cst.FunctionDef, updated_node: cst.FunctionDef
    ) -> cst.FunctionDef:
        if original_node.name.value != "open_checkout":
            return updated_node
        body = updated_node.body
        if not isinstance(body, cst.IndentedBlock) or len(body.body) != 2:
            raise ValueError("Unexpected fixed checkout step shape")
        action, remainder = body.body
        if not isinstance(action, cst.SimpleStatementLine) or not isinstance(
            remainder, cst.SimpleStatementLine
        ):
            raise ValueError("Expected two standalone checkout statements")
        if not action.deep_equals(
            cst.parse_statement(
                "# Keep the setup comment when comparing the two renderers.\n"
                "read_total()\n"
            )
        ):
            raise ValueError("Expected one exact checkout read")
        return updated_node.with_changes(
            body=body.with_changes(
                body=(remainder.with_changes(leading_lines=action.leading_lines),)
            )
        )


class InvertTotalCheck(cst.CSTTransformer):
    def leave_Comparison(
        self, original_node: cst.Comparison, updated_node: cst.Comparison
    ) -> cst.Comparison:
        if not original_node.deep_equals(
            cst.parse_expression("actual == int(expected)")
        ):
            return updated_node
        (target,) = updated_node.comparisons
        return updated_node.with_changes(
            comparisons=(target.with_changes(operator=cst.NotEqual()),)
        )


def replace_once(source: str, original: str, replacement: str) -> str:
    if source.count(original) != 1:
        raise ValueError("The fixed fixture must contain exactly one target")
    return source.replace(original, replacement, 1)


def fixture_hashes() -> dict[str, str]:
    return {
        path.relative_to(FIXTURE).as_posix(): hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
        for path in sorted(FIXTURE.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    }


class GaugeSpike:
    def __init__(
        self,
        root: Path,
        *,
        process_runner: Callable[
            [list[str], Path, dict[str, str], bool, float],
            subprocess.CompletedProcess[bytes],
        ]
        | None = None,
    ) -> None:
        self.root = root
        self.process_runner = process_runner
        self.results: list[dict[str, object]] = []
        self.env = {
            **os.environ,
            "GAUGE_PYTHON_COMMAND": sys.executable,
            "GAUGE_TELEMETRY_ENABLED": "false",
            "PIP_NO_INDEX": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONOPTIMIZE": "0",
            "check_updates": "false",
            "screenshot_on_failure": "false",
        }
        name = "gauge.exe" if sys.platform == "win32" else "gauge"
        candidates = [
            Path(folder) / name
            for folder in os.get_exec_path(self.env)
            if Path(folder).is_absolute()
        ]
        executable = next(
            (
                path
                for path in candidates
                if path.is_file() and os.access(path, os.X_OK)
            ),
            None,
        )
        if executable is None:
            raise RuntimeError(
                "The Gauge executable was not found on the configured PATH"
            )
        self.executable = executable.resolve(strict=True)

    def copy_fixture(self, label: str) -> Path:
        case = self.root / label
        return shutil.copytree(
            FIXTURE, case, ignore=shutil.ignore_patterns("__pycache__")
        )

    def invoke(
        self,
        case: Path,
        label: str,
        args: list[str],
        *,
        capture_report: bool = True,
        parse_report: bool = True,
        timeout: float = 20,
    ) -> tuple[int, list[dict[str, Any]]]:
        command = ["gauge", *args, "--machine-readable", SPEC.as_posix()]
        argv = [str(self.executable), *command[1:]]
        started = time.perf_counter()
        try:
            if self.process_runner is None:
                outcome = subprocess.run(
                    argv,
                    cwd=case,
                    env=self.env,
                    stdout=subprocess.PIPE if capture_report else subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    timeout=timeout,
                    check=False,
                )
            else:
                outcome = self.process_runner(
                    argv, case, self.env, capture_report, timeout
                )
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as error:
            self.results.append(
                {
                    "case": case.name,
                    "command": command,
                    "exit": None,
                    "seconds": round(time.perf_counter() - started, 3),
                    "timed_out": isinstance(error, subprocess.TimeoutExpired),
                    "cancelled": isinstance(error, KeyboardInterrupt),
                }
            )
            raise
        if capture_report:
            (case / f"{label}.stdout.jsonl").write_bytes(outcome.stdout)
        (case / f"{label}.stderr.txt").write_bytes(outcome.stderr)
        self.results.append(
            {
                "case": case.name,
                "command": command,
                "exit": outcome.returncode,
                "seconds": round(time.perf_counter() - started, 3),
            }
        )
        if not parse_report:
            return outcome.returncode, []
        events = [
            json.loads(line)
            for line in (outcome.stdout or b"").splitlines()
            if line.strip()
        ]
        return outcome.returncode, events

    def run(
        self, case: Path, scenario: str, *, line: int | None = None, error: str = ""
    ) -> None:
        code, events = self.invoke(
            case,
            "run",
            ["run", "--verbose", "--install-plugins=false", "--scenario", scenario],
        )
        started = [event for event in events if event["type"] == "scenarioStart"]
        ended = [event for event in events if event["type"] == "scenarioEnd"]
        if line is None:
            if code != 0 or started or ended:
                raise RuntimeError("Unexpected runner evidence for a missing scenario")
            return

        status = "fail" if error else "pass"
        expected = (scenario, line)
        if (
            len(started) != 1
            or len(ended) != 1
            or (started[0]["name"], started[0]["line"]) != expected
            or started[0]["id"] != ended[0]["id"]
            or not Path(ended[0]["filename"]).resolve().is_relative_to(case)
            or ended[0]["result"]["status"] != status
            or code != int(bool(error))
        ):
            raise RuntimeError(
                f"Scenario outcome did not match the fixed oracle: {scenario}"
            )
        if error:
            errors = ended[0]["result"]["errors"]
            if len(errors) != 1 or not (
                errors[0]["message"] == error
                and errors[0]["text"].startswith('Total is "')
            ):
                raise RuntimeError(f"Unexpected failed step: {errors}")

    def validate(self, case: Path, *, invalid: bool = False) -> None:
        code, events = self.invoke(case, "validate", ["validate", "--hide-suggestion"])
        if bool(code) != invalid or (
            invalid
            and not any("Unknown checkout step" in str(event) for event in events)
        ):
            raise RuntimeError("Gauge validation did not match the fixed spec variant")


def main() -> None:
    if version("getgauge") != "0.5.1":
        raise RuntimeError(
            "Use the pinned runner to avoid Gauge's automatic dependency install"
        )
    before = fixture_hashes()
    QUALITY.mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="gauge-spike-", dir=QUALITY))
    spike = GaugeSpike(root)
    try:
        control = spike.copy_fixture("s1-control")
        spike.run(control, EFFECTIVE, line=3)
        spike.run(
            spike.copy_fixture("s1-failed-step"),
            "Deliberate failure",
            line=7,
            error="Expected total 100, observed 90",
        )
        spike.run(spike.copy_fixture("s1-no-scenario"), "Missing scenario")

        source = (FIXTURE / STEPS).read_bytes().decode()
        comment = "# Keep the setup comment when comparing the two renderers."
        if comment not in source or comment in ast.unparse(ast.parse(source)):
            raise RuntimeError("The AST round-trip comparison changed")
        mutant = cst.parse_module(source).visit(RemoveCheckoutRead()).code
        if mutant != replace_once(source, "    read_total()\n", ""):
            raise RuntimeError("LibCST introduced an unexpected change")
        case = spike.copy_fixture("s2-python-action")
        (case / STEPS).write_bytes(mutant.encode())
        spike.run(case, EFFECTIVE, line=3, error="Expected total 90, observed 0")
        inverted = cst.parse_module(source).visit(InvertTotalCheck()).code
        if inverted != replace_once(
            source, "actual == int(expected)", "actual != int(expected)"
        ):
            raise RuntimeError("LibCST introduced an unexpected change")
        case = spike.copy_fixture("s2-python-assertion")
        (case / STEPS).write_bytes(inverted.encode())
        spike.run(case, EFFECTIVE, line=3, error="Expected total 90, observed 90")

        spec = (FIXTURE / SPEC).read_bytes().decode()
        for name, old, new, error in (
            (
                "s3-deletion",
                "## Effective total oracle\n* Open checkout\n",
                "## Effective total oracle\n",
                "Expected total 90, observed None",
            ),
            (
                "s3-argument",
                'Total is "90"',
                'Total is "100"',
                "Expected total 100, observed 90",
            ),
            ("s3-unbound", 'Total is "90"', "Unknown checkout step", ""),
        ):
            case = spike.copy_fixture(name)
            (case / SPEC).write_bytes(replace_once(spec, old, new).encode())
            spike.validate(case, invalid=(name == "s3-unbound"))
            if error:
                spike.run(case, EFFECTIVE, line=3, error=error)
    finally:
        print(
            json.dumps(
                {
                    "raw_artifacts": root.relative_to(QUALITY.parent).as_posix(),
                    "fixture_sha256": before,
                    "trials": spike.results,
                },
                indent=2,
            )
        )
    if fixture_hashes() != before:
        raise RuntimeError("The original Gauge fixture changed")


if __name__ == "__main__":
    main()
