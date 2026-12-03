"""Plan, run and replay the fixed NiceGUI example with native Gauge."""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, replace
from importlib.metadata import version
from pathlib import Path
from typing import Any, BinaryIO, cast

from mutant import process as runner_process
from mutant.campaign import Exit, Limits, RunnerUnavailable, exit_for, run_campaign
from mutant.checkout_evidence import (
    CAPTURE_LIMIT,
    Capture,
    Run,
    Selection,
    assess_baseline,
    normalize_gauge,
    terminal_assertion_frames,
)
from mutant.classifier import (
    Activation,
    Attribution,
    Baseline,
    Evidence,
    PlanValidity,
    ReportStatus,
    RunOutcome,
)
from mutant.identity import canonical_id
from mutant.instrumentation import BROWSER_FILE, CASE_FILE, STEPS_FILE
from mutant.nicegui import OPERATOR, OPERATOR_VERSION, LabelMutation, Status
from mutant.nicegui_plan import (
    DISCOVERY_LIMITS,
    SCENARIOS,
    SPEC,
    STEPS,
    VERSIONS_USED,
    demo_sources,
    discover_labels,
    value_oracle,
)
from mutant.probe import loopback_origin, strict_object
from mutant.process import research_environment, run_bounded
from mutant.project import VERSIONS, Oracle
from mutant.report import REPORT_LIMIT, Entry, Family, render_html
from mutant.testware import gauge_selection
from mutant.workspace import checked_directory, read_member

SOURCE = Path(__file__).resolve().parent
LIMITS = Limits(seconds=120, experiment_seconds=45, max_mutants=2)
FIXTURE_URL = re.compile(
    rb"Uvicorn running on (http://127\.0\.0\.1:[1-9][0-9]{0,4}) \("
)
DIGEST = re.compile(r"[a-f0-9]{64}")


def files() -> dict[str, bytes]:
    return demo_sources(SOURCE, "mutation.toml")


def snapshot() -> tuple[dict[str, bytes], LabelMutation, str, tuple[Entry, ...], bytes]:
    source = files()
    settings = tomllib.loads(source["mutation.toml"].decode())
    mutation = LabelMutation(**settings["label"])
    if settings.keys() != {"label"}:
        raise ValueError("The demo accepts one label declaration")
    fingerprint = canonical_id(
        [
            1,
            OPERATOR,
            OPERATOR_VERSION,
            VERSIONS_USED,
            asdict(LIMITS),
            {name: hashlib.sha256(body).hexdigest() for name, body in source.items()},
        ]
    )
    entries = tuple(
        Entry(canonical_id([fingerprint, name]), Family.BEHAVIOR, OPERATOR, name, None)
        for name in SCENARIOS
    )
    plan = (
        json.dumps(
            {
                "schema_version": 1,
                "fingerprint": fingerprint,
                "mutation": asdict(mutation),
                "experiments": [
                    {"id": row.id, "scenario": row.scenario} for row in entries
                ],
            },
            indent=2,
        ).encode()
        + b"\n"
    )
    return source, mutation, fingerprint, entries, plan


def optional_capture(case: Path, member: str) -> bytes | None:
    try:
        return read_member(case, member, limit=CAPTURE_LIMIT)
    except FileNotFoundError:
        return None


@contextmanager
def fixture(
    source: dict[str, bytes], application_python: Path, output: Path
) -> Iterator[str]:
    """Start the snapshotted app on a port bound by the child itself."""
    python = application_python.absolute()
    if not python.is_file() or (
        sys.platform == "win32" and python.suffix.lower() != ".exe"
    ):
        raise ValueError("Give the path to the fixture's native Python executable")
    with tempfile.TemporaryDirectory(prefix="app-", dir=output) as directory:
        work = Path(directory)
        application = work / "application.py"
        members = {
            member: source[member] for member in ("application.py", "requirements.txt")
        }
        for member, body in members.items():
            (work / member).write_bytes(body)
        log = work / "startup.log"
        env = research_environment(dict(os.environ))
        env["NO_COLOR"] = "1"
        argv = [str(python), "-I", str(application)]
        with log.open("xb") as capture, ExitStack() as cleanup:
            if sys.platform == "win32":
                process = cleanup.enter_context(
                    runner_process._windows_process(
                        argv,
                        work,
                        env,
                        cast(BinaryIO, capture),
                        subprocess.STDOUT,
                    )
                )
            else:
                process = subprocess.Popen(
                    argv,
                    cwd=work,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=capture,
                    stderr=subprocess.STDOUT,
                )
                cleanup.callback(process.wait, timeout=5)
                cleanup.callback(process.kill)
            try:
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline and process.poll() is None:
                    with log.open("rb") as stream:
                        match = FIXTURE_URL.search(stream.read(CAPTURE_LIMIT))
                    if match is not None:
                        yield loopback_origin(match[1].decode("ascii"))
                        if process.poll() is not None:
                            raise RunnerUnavailable(
                                "The NiceGUI fixture exited during execution"
                            )
                        break
                    time.sleep(0.05)
                else:
                    raise ValueError(
                        "The pinned NiceGUI fixture did not start on loopback"
                    )
            finally:
                if any(
                    read_member(work, member) != body
                    for member, body in members.items()
                ):
                    raise RuntimeError(
                        "The copied NiceGUI application changed during execution"
                    )


def browser_evidence(raw: bytes | None, mutation: LabelMutation) -> dict[str, Any]:
    if raw is None:
        return {}
    data = strict_object(raw)
    if (
        data.keys()
        != {
            "status",
            "matches",
            "applications",
            "observed_text",
            "chromium",
            "upstream_sha256",
            "forwarded_sha256",
        }
        or data["status"] not in tuple(Status)
        or any(
            type(data[field]) is not int or data[field] not in (0, 1)
            for field in ("matches", "applications")
        )
        or data["observed_text"] not in (None, mutation.original, mutation.replacement)
        or not isinstance(data["chromium"], str)
        or re.fullmatch(r"[0-9]{1,6}(\.[0-9]{1,6}){3}", data["chromium"]) is None
        or any(
            data[field] is not None
            and (
                not isinstance(data[field], str)
                or DIGEST.fullmatch(data[field]) is None
            )
            for field in ("upstream_sha256", "forwarded_sha256")
        )
    ):
        raise ValueError("Invalid NiceGUI browser evidence")
    return data


def match_observation(
    data: dict[str, Any], mutation: LabelMutation, enabled: bool
) -> bool:
    expected_status = Status.APPLIED if enabled else Status.PASSTHROUGH
    expected_text = mutation.replacement if enabled else mutation.original
    upstream = data.get("upstream_sha256")
    forwarded = data.get("forwarded_sha256")
    return (
        data.get("status") == expected_status
        and data.get("observed_text") == expected_text
        and data.get("chromium") == VERSIONS["chromium"]
        and type(data.get("matches")) is int
        and data["matches"] == 1
        and type(data.get("applications")) is int
        and data["applications"] == int(enabled)
        and isinstance(upstream, str)
        and DIGEST.fullmatch(upstream) is not None
        and isinstance(forwarded, str)
        and DIGEST.fullmatch(forwarded) is not None
        and (upstream != forwarded) == enabled
    )


def assertion_matches(
    oracle: Oracle, case: Path, step: str, message: str, stack: str
) -> bool:
    frames = terminal_assertion_frames(message, stack)
    return (
        step == oracle.step
        and message == oracle.failure
        and bool(frames)
        and frames[-1]
        == f'  File "{case / oracle.member}", line {oracle.line}, in {oracle.function}'
    )


class Demo:
    def __init__(
        self,
        source: dict[str, bytes],
        output: Path,
        origin: str,
        mutations: dict[str, LabelMutation],
    ):
        self.source = source
        self.output = output
        self.origin = loopback_origin(origin)
        self.mutations = mutations
        self.evidence: list[dict[str, Any]] = []
        self.env = research_environment(dict(os.environ))
        self.env.update(
            GAUGE_PYTHON_COMMAND=sys.executable,
            GAUGE_TELEMETRY_ENABLED="false",
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONOPTIMIZE="0",
            PIP_NO_INDEX="1",
            check_updates="false",
            screenshot_on_failure="false",
        )
        gauge = shutil.which("gauge", path=self.env.get("PATH", ""))
        if gauge is None or not Path(gauge).is_absolute():
            raise ValueError("Gauge is missing from absolute PATH entries")
        self.gauge = gauge

    def prepare(self, deadline: float) -> None:
        for tool, actual in (
            ("python", platform.python_version()),
            ("getgauge", version("getgauge")),
            ("playwright", version("playwright")),
        ):
            if actual != VERSIONS_USED[tool]:
                raise ValueError(f"{tool} differs from the planned demo toolchain")
        result = run_bounded(
            [self.gauge, "--version"],
            self.output,
            self.env,
            True,
            min(8.0, deadline - time.monotonic()),
        )
        if result.returncode or not all(
            line.encode() in result.stdout.splitlines()
            for line in (
                f"Gauge version: {VERSIONS['gauge']}",
                f"python ({VERSIONS['getgauge']})",
            )
        ):
            raise ValueError(
                "Gauge CLI or Python plugin differs from the planned demo toolchain"
            )

    def sample(
        self,
        row: Entry,
        deadline: float,
        *,
        side: str,
        baseline_hash: str | None = None,
    ) -> tuple[Run, dict[str, Any]]:
        enabled = side != "control"
        mutation = self.mutations[row.id]
        label = replace(mutation, element_id=999) if side == "no-match" else mutation
        line, steps = gauge_selection(self.source[SPEC], row.scenario)
        selection = Selection(row.scenario, line, steps)
        config = {
            "origin": self.origin,
            "label": asdict(label),
            "enabled": enabled,
            "disconnect": side == "disconnect",
            "diagnostic": side in {"no-match", "disconnect"},
            "step_sources": [STEPS],
        }
        with tempfile.TemporaryDirectory(prefix="gauge-", dir=self.output) as directory:
            case = Path(directory)
            members = {
                member: self.source[member] for member in ("manifest.json", SPEC, STEPS)
            }
            for name, body in members.items():
                path = case / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(body)
            (case / CASE_FILE).write_text(json.dumps(config), encoding="utf-8")
            # The Gauge worker loads MUTANT from the installed or editable environment.
            result = run_bounded(
                [
                    self.gauge,
                    "run",
                    "--verbose",
                    "--install-plugins=false",
                    "--scenario",
                    selection.name,
                    "--machine-readable",
                    SPEC,
                ],
                case,
                {**self.env, "PYTHONPATH": str(case)},
                True,
                deadline - time.monotonic(),
                max_output=2 * 1024 * 1024,
            )
            if any(read_member(case, name) != body for name, body in members.items()):
                raise RunnerUnavailable("Gauge changed a copied source file")
            raw = None
            malformed = False
            try:
                raw = optional_capture(case, BROWSER_FILE)
                browser = browser_evidence(raw, label)
            except (ValueError, RecursionError):
                browser = {}
                malformed = True
            confirmed = match_observation(browser, label, enabled)
            upstream_same = (
                baseline_hash is not None
                and browser.get("upstream_sha256") == baseline_hash
            )
            activation = Activation.UNKNOWN
            if enabled and confirmed and upstream_same:
                activation = Activation.ACTIVATED
            elif (not enabled and confirmed) or (
                browser.get("status") == Status.NO_MATCH
                and browser.get("chromium") == VERSIONS["chromium"]
                and browser["matches"] == 0
                and browser["applications"] == 0
                and browser["upstream_sha256"] is None
                and browser["forwarded_sha256"] is None
            ):
                activation = Activation.NOT_ACTIVATED

            oracle = value_oracle(label.replacement).locate(self.source[STEPS])

            def at_oracle(step: str, message: str, stack: str) -> bool:
                return (
                    activation is Activation.ACTIVATED
                    and row.scenario == SCENARIOS[1]
                    and assertion_matches(oracle, case, step, message, stack)
                )

            normalized = normalize_gauge(
                Capture(
                    case,
                    result.returncode,
                    result.stdout,
                    optional_capture(case, STEPS_FILE),
                    raw,
                    (),
                    spec=Path(SPEC),
                ),
                selection,
                target=label.locator,
                enabled=enabled,
                activation=activation,
                chromium=browser["chromium"] if confirmed else None,
                target_failure=at_oracle,
                expected_reads=(),
            )
            attributed = normalized.attribution is Attribution.TARGET_ASSERTION
            if malformed:
                normalized = replace(
                    normalized,
                    report=ReportStatus.MALFORMED,
                    outcome=RunOutcome.INFRA_ERROR,
                    detail="INVALID_BROWSER_EVIDENCE",
                )
            if attributed:
                normalized = replace(
                    normalized,
                    attribution=Attribution.RELEVANT_ASSERTION,
                    detail="AVAILABILITY_VALUE_ASSERTION_FAILED",
                )
            self.evidence.append(
                {
                    "id": row.id,
                    "scenario": row.scenario,
                    "side": side,
                    "target": label.locator,
                    "transport": "INVALID_BROWSER_EVIDENCE"
                    if malformed
                    else browser.get("status", "NO_OBSERVATION"),
                    "browser": browser,
                    "gauge": normalized.detail,
                    "outcome": normalized.outcome,
                    "report": normalized.report,
                    "activation": normalized.activation,
                    "attribution": normalized.attribution,
                    "exit": result.returncode,
                    "assertion": asdict(oracle) if attributed else None,
                }
            )
            return normalized, browser

    def execute(self, row: Entry, deadline: float) -> Evidence:
        baseline = Baseline.NOT_RUN
        try:
            first, data = self.sample(row, deadline, side="control")
            second, repeated = self.sample(row, deadline, side="control")
            baseline = assess_baseline((first, second))
            upstream = data.get("upstream_sha256")
            if baseline is Baseline.PASS and (
                not isinstance(upstream, str)
                or upstream != repeated.get("upstream_sha256")
            ):
                baseline = Baseline.FLAKY
            if baseline is Baseline.PASS:
                variant, _ = self.sample(
                    row, deadline, side="variant", baseline_hash=upstream
                )
                return Evidence(
                    plan=PlanValidity.VALID,
                    baseline=baseline,
                    report=variant.report,
                    activation=variant.activation,
                    attribution=variant.attribution,
                    outcome=variant.outcome,
                )
            outcome = RunOutcome.NOT_RUN
        except subprocess.TimeoutExpired:
            self.evidence.append({"id": row.id, "gauge": "RUNNER_TIMEOUT"})
            outcome = RunOutcome.TIMEOUT
        except (OSError, RuntimeError) as error:
            raise RunnerUnavailable("The Gauge run could not be collected") from error
        return Evidence(
            plan=PlanValidity.VALID,
            baseline=baseline,
            report=ReportStatus.INCOMPLETE,
            activation=Activation.UNKNOWN,
            attribution=Attribution.UNKNOWN,
            outcome=outcome,
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    planner = commands.add_parser("plan")
    planner.add_argument("--output", type=Path, required=True)
    planner.add_argument("--discover", action="store_true")
    planner.add_argument("--config", default="discovery.toml")
    for name in ("run", "replay", "diagnostics"):
        command = commands.add_parser(name)
        command.add_argument("--app-python", type=Path, required=True)
        command.add_argument("--output-dir", type=Path, required=True)
        command.add_argument("--plan-file", type=Path, required=True)
        command.add_argument("--config", default="discovery.toml")
        if name == "replay":
            command.add_argument("--mutant", required=True)
    args = parser.parse_args(argv)
    try:
        incoming = None
        discover = args.command == "plan" and args.discover
        if args.command != "plan":
            incoming = read_member(
                args.plan_file.parent, args.plan_file.name, limit=REPORT_LIMIT
            )
            document = json.loads(incoming)
            discover = isinstance(document, dict) and document.get("discovery") == {
                "backend": "nicegui"
            }
        if discover:
            if args.command == "diagnostics":
                raise ValueError("Diagnostics use the declared single-label plan")
            discovered = discover_labels(SOURCE, args.config)
            source, fingerprint, planned, mutations, plan = (
                discovered.source,
                discovered.fingerprint,
                discovered.entries,
                discovered.mutations,
                discovered.plan,
            )
            limits = DISCOVERY_LIMITS
        else:
            source, mutation, fingerprint, planned, plan = snapshot()
            mutations = {row.id: mutation for row in planned}
            limits = LIMITS
        destination = args.output if args.command == "plan" else args.output_dir
        output = checked_directory(destination.parent) / destination.name
        if (
            ".." in destination.parts
            or output.is_relative_to(SOURCE)
            or SOURCE.is_relative_to(output)
        ):
            raise ValueError("Use a separate output location outside the demo inputs")
        if args.command == "plan":
            with output.open("xb") as stream:
                stream.write(plan)
            return Exit.PASS
        if incoming != plan:
            raise ValueError("The plan is stale or does not match the demo inputs")
        if args.command == "replay":
            planned = tuple(entry for entry in planned if entry.id == args.mutant)
            if not planned:
                raise ValueError("The requested mutant is absent from the current plan")
        output.mkdir()
        try:
            with fixture(source, args.app_python, output) as origin:
                demo = Demo(source, output, origin, mutations)
                try:
                    if args.command == "diagnostics":
                        deadline = time.monotonic() + 30
                        demo.prepare(deadline)
                        demo.sample(planned[1], deadline, side="no-match")
                        demo.sample(planned[0], deadline, side="disconnect")
                        expected = [
                            (
                                Status.NO_MATCH,
                                RunOutcome.PASS,
                                Activation.NOT_ACTIVATED,
                            ),
                            (
                                Status.TRANSPORT_ERROR,
                                RunOutcome.PASS,
                                Activation.UNKNOWN,
                            ),
                        ]
                        actual = [
                            (row["transport"], row["outcome"], row["activation"])
                            for row in demo.evidence
                        ]
                        return Exit.PASS if actual == expected else Exit.INCOMPLETE
                    report = run_campaign(
                        fingerprint,
                        planned,
                        demo.execute,
                        limits=limits,
                        prepare=demo.prepare,
                    )
                finally:
                    (output / "evidence.jsonl").write_bytes(
                        "".join(
                            json.dumps(row) + "\n" for row in demo.evidence
                        ).encode(),
                    )
            (output / "report.json").write_bytes(report.json().encode())
            (output / "report.html").write_bytes(render_html(report).encode())
            print(f"{report.data()['status']}. Report written to {output}")
            return exit_for(report, {})
        finally:
            current = demo_sources(SOURCE, args.config) if discover else files()
            if current != source:
                raise RuntimeError("The demo source changed during execution")
    except (
        OSError,
        ValueError,
        RuntimeError,
        TypeError,
        KeyError,
        RecursionError,
        subprocess.TimeoutExpired,
    ) as error:
        print(f"NiceGUI demo error: {error}", file=sys.stderr)
        return Exit.INVALID_INPUT


if __name__ == "__main__":
    sys.exit(main())
