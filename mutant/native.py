"""Execute a planned trial with native Gauge and a disposable loopback fixture."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, replace
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib.metadata import distribution, version
from pathlib import Path
from threading import Thread

from .browser_boundary import DOCUMENT_HEADERS
from .campaign import RunnerUnavailable
from .checkout_evidence import (
    CAPTURE_LIMIT,
    Capture,
    Run,
    assess_baseline,
    normalize_gauge,
    terminal_assertion_frames,
)
from .classifier import (
    Activation,
    Attribution,
    Baseline,
    Evidence,
    PlanValidity,
    ReportStatus,
    RunOutcome,
)
from .instrumentation import (
    API_FILE,
    BROWSER_FILE,
    CASE_FILE,
    ENTERED_FILE,
    HTML_FILE,
    LOCATORS_FILE,
    MARKER,
    RETURNED_FILE,
    STEPS_FILE,
)
from .probe import HTTP_OPERATORS, strict_object
from .process import research_environment, run_bounded
from .project import VERSIONS, Project, Trial
from .testware import Operator, apply
from .workspace import checked_directory, read_member

_TIMEOUT = (ReportStatus.INCOMPLETE, RunOutcome.TIMEOUT, Attribution.EXECUTION_ONLY)


def _nodata(plan: PlanValidity, baseline: Baseline = Baseline.NOT_RUN) -> Evidence:
    return Evidence(
        plan=plan,
        baseline=baseline,
        report=ReportStatus.MISSING,
        activation=Activation.UNKNOWN,
        outcome=RunOutcome.NOT_RUN,
        attribution=Attribution.NONE,
    )


def _capture(root: Path, member: str) -> bytes | None:
    try:
        return read_member(root, member, limit=CAPTURE_LIMIT)
    except FileNotFoundError:
        return None


@contextmanager
def _fixture(
    project: Project,
) -> Iterator[tuple[str, list[tuple[str, str, str | None]]]]:
    resources = {
        "/": (project.files[project.html], "text/html; charset=utf-8"),
        project.api_path: (project.files[project.api_source], "application/json"),
    }
    calls: list[tuple[str, str, str | None]] = []

    class Handler(BaseHTTPRequestHandler):
        timeout = 2.0

        def do_GET(self) -> None:
            length = self.headers.get("Content-Length")
            calls.append(("GET", self.path, length))
            if self.path not in resources or length is not None or len(calls) > 2:
                self.send_error(404)
                return
            body, content_type = resources[self.path]
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            if self.path == "/":
                for header, value in DOCUMENT_HEADERS.items():
                    self.send_header(header, value)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(
            target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        )
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", calls
        finally:
            server.shutdown()
            thread.join(timeout=3)


class NativeRunner:
    def __init__(
        self, project: Project, output: Path, browser_libs: Path | None = None
    ) -> None:
        self.project = project
        self.output = checked_directory(output)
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
        if browser_libs is not None:
            if sys.platform != "linux":
                raise ValueError(
                    "A browser library directory is supported only on Linux"
                )
            self.env["LD_LIBRARY_PATH"] = str(checked_directory(browser_libs))
        native_name = "gauge.exe" if sys.platform == "win32" else "gauge"
        for directory in os.get_exec_path(self.env):
            candidate = Path(directory) / native_name
            if (
                candidate.is_absolute()
                and candidate.is_file()
                and os.access(candidate, os.X_OK)
            ):
                self.gauge = str(candidate.resolve(strict=True))
                break
        else:
            raise ValueError("Gauge CLI is missing from absolute PATH entries")
        if sys.implementation.name != "cpython" or not (
            (3, 12, 4) <= sys.version_info[:3] < (3, 14)
            and sys.version_info.releaselevel == "final"
        ):
            raise ValueError("The native runner requires CPython 3.12.4+ or 3.13")
        for tool, actual in (
            ("getgauge", version("getgauge")),
            ("playwright", version("playwright")),
        ):
            if actual != VERSIONS[tool]:
                raise ValueError(f"{tool} version differs from the planned toolchain")
        self.verified = False
        self.evidence: list[dict[str, object]] = []

    def prepare(self, deadline: float) -> None:
        remaining = min(8.0, deadline - time.monotonic())
        if remaining <= 0:
            raise RunnerUnavailable("The campaign expired before Gauge verification")
        try:
            native = run_bounded(
                [self.gauge, "--version"], self.output, self.env, True, remaining
            )
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
            raise RunnerUnavailable(
                "Gauge verification did not finish safely"
            ) from error
        summary = native.stdout.splitlines()
        if (
            native.returncode != 0
            or f"Gauge version: {VERSIONS['gauge']}".encode() not in summary
            or f"python ({VERSIONS['getgauge']})".encode() not in summary
        ):
            raise ValueError(
                "Gauge CLI or Python plugin differs from the planned toolchain"
            )
        self.verified = True

    def check_browser(self) -> None:
        probe = (
            "from playwright.sync_api import sync_playwright\n"
            "with sync_playwright() as pw:\n"
            "    browser = pw.chromium.launch(timeout=8000)\n"
            "    print(browser.version)\n"
            "    browser.close()\n"
        )
        result = run_bounded(
            [sys.executable, "-I", "-c", probe], self.output, self.env, True, 12
        )
        if result.returncode or result.stdout.strip() != VERSIONS["chromium"].encode(
            "ascii"
        ):
            raise ValueError(
                "Chromium could not start or differs from the planned version"
            )

    def _invoke(
        self, case: Path, args: list[str], deadline: float, *, spec: str
    ) -> subprocess.CompletedProcess[bytes]:
        remaining = deadline - time.monotonic()
        argv = [self.gauge, *args, "--machine-readable", spec]
        if remaining <= 0:
            raise subprocess.TimeoutExpired(argv, 0)
        return run_bounded(
            argv,
            case,
            {**self.env, "PYTHONPATH": str(case)},
            True,
            remaining,
            max_output=2 * 1024 * 1024,
        )

    def execute(self, trial: Trial, deadline: float) -> Evidence:
        if not self.verified:
            raise RunnerUnavailable("Gauge has not been verified")
        if trial.unsupported:
            return _nodata(PlanValidity.UNSUPPORTED)
        edit = trial.edit
        playwright = edit is not None and (
            trial.row.family.value == "test_code" or trial.row.comparison is not None
        )
        helper = (
            (edit.target.member, edit.target.scope)
            if playwright and edit is not None
            else (None, None)
        )
        baseline = Baseline.NOT_RUN
        try:
            first = self._run(trial, deadline, variant=False, helper=helper)
            second = self._run(trial, deadline, variant=False, helper=helper)
            if first is None or second is None:
                return _nodata(PlanValidity.VALID, Baseline.FAILED)
            baseline = assess_baseline((first, second))
            if baseline is not Baseline.PASS:
                return _nodata(PlanValidity.VALID, baseline)
            mutant = self._run(trial, deadline, variant=True, helper=helper)
            if mutant is None:
                return _nodata(PlanValidity.INVALID, baseline)
            return Evidence(
                plan=PlanValidity.VALID,
                baseline=baseline,
                report=mutant.report,
                activation=mutant.activation,
                outcome=mutant.outcome,
                attribution=mutant.attribution,
            )
        except subprocess.TimeoutExpired:
            self.evidence.append(
                {"experiment_id": trial.row.id, "status": "RUNNER_TIMEOUT"}
            )
            return Evidence(
                plan=PlanValidity.VALID,
                baseline=baseline if baseline is Baseline.PASS else Baseline.FAILED,
                report=_TIMEOUT[0],
                activation=Activation.UNKNOWN,
                outcome=_TIMEOUT[1],
                attribution=_TIMEOUT[2],
            )
        except (OSError, RuntimeError) as error:
            raise RunnerUnavailable(
                "The native run could not be collected safely"
            ) from error

    def _run(
        self,
        trial: Trial,
        deadline: float,
        *,
        variant: bool,
        helper: tuple[str | None, str | None],
    ) -> Run | None:
        project = self.project
        edit = trial.applied_edit(variant)
        mutation_enabled = variant and (
            trial.row.operator in HTTP_OPERATORS or trial.row.comparison is not None
        )
        target = trial.edit.target if trial.edit is not None else None
        locators = (
            [target.site, target.replacement]
            if target is not None and target.operator is Operator.PLAYWRIGHT_LOCATOR
            else []
        )
        selection = trial.mutant_selection if variant else trial.selection
        html = project.files[project.html]
        original = project.files[project.api_source]
        changed = trial.probe.replacement(original) if mutation_enabled else original
        members = {
            member: project.files[member]
            for member in ("manifest.json", trial.spec, *project.step_sources)
        }
        if edit is not None:
            members[edit.target.member] = apply(edit, members[edit.target.member])
        with tempfile.TemporaryDirectory(
            prefix="native-", dir=self.output
        ) as directory:
            case = Path(directory)
            members.update({API_FILE: original, HTML_FILE: html})
            for name, body in members.items():
                path = case / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(body)
            try:
                validation = self._invoke(
                    case, ["validate", "--hide-suggestion"], deadline, spec=trial.spec
                )
                if validation.returncode:
                    if (
                        b"[ValidationError]" in validation.stdout
                        or b"[ParseError]" in validation.stdout
                    ):
                        self.evidence.append(
                            {
                                "experiment_id": trial.row.id,
                                "side": "variant" if variant else "control",
                                "status": "GAUGE_VALIDATION_REJECTED",
                            }
                        )
                        return None
                    raise RunnerUnavailable(
                        "Gauge validation terminated without a diagnostic"
                    )
                with _fixture(project) as (origin, calls):
                    (case / CASE_FILE).write_text(
                        json.dumps(
                            {
                                "origin": origin,
                                "api": project.api_path,
                                "probe": asdict(trial.probe),
                                "apply": mutation_enabled,
                                "helper": helper[0],
                                "scope": helper[1],
                                "locators": locators,
                                "step_sources": project.step_sources,
                            }
                        ),
                        encoding="utf-8",
                    )
                    result = self._invoke(
                        case,
                        [
                            "run",
                            "--verbose",
                            "--install-plugins=false",
                            "--scenario",
                            selection.name,
                        ],
                        deadline,
                        spec=trial.spec,
                    )
                browser = _capture(case, BROWSER_FILE)
                before = _capture(case, ENTERED_FILE)
                after = _capture(case, RETURNED_FILE)
                observed = self._normalize(
                    trial,
                    Capture(
                        case,
                        result.returncode,
                        result.stdout,
                        _capture(case, STEPS_FILE),
                        browser,
                        tuple(calls),
                        spec=Path(trial.spec),
                    ),
                    variant=variant,
                    mutation_enabled=mutation_enabled,
                    original=original,
                    changed=changed,
                    before=before,
                    after=after,
                    helper=helper[0],
                )
            finally:
                if any(
                    read_member(case, member) != body
                    for member, body in members.items()
                ):
                    raise RunnerUnavailable(
                        "Gauge changed a copied source during execution"
                    )
            return observed

    def _normalize(
        self,
        trial: Trial,
        capture: Capture,
        *,
        variant: bool,
        mutation_enabled: bool,
        original: bytes,
        changed: bytes,
        before: bytes | None,
        after: bytes | None,
        helper: str | None,
    ) -> Run:
        selection = trial.mutant_selection if variant else trial.selection
        site_edit = trial.edit if variant else None
        edit = trial.applied_edit(variant)
        malformed = False
        try:
            browser = (
                strict_object(capture.browser) if capture.browser is not None else {}
            )
        except ValueError:
            browser = {}
            malformed = True
        expected_reads = (("GET", "/", None), ("GET", self.project.api_path, None))
        expected = trial.probe.observation(mutation_enabled)
        locator_trial = trial.row.operator == Operator.PLAYWRIGHT_LOCATOR
        locators_verified = (
            not locator_trial or _capture(capture.workspace, LOCATORS_FILE) == MARKER
        )
        delivered = (
            type(browser.get("observed")) is type(expected)
            and browser
            == {
                "upstream_sha256": hashlib.sha256(original).hexdigest(),
                "delivered_sha256": hashlib.sha256(changed).hexdigest(),
                "observed": expected,
                "chromium": VERSIONS["chromium"],
                "apply": mutation_enabled,
            }
            and browser.get("apply") is mutation_enabled
            and capture.requests == expected_reads
        )
        chromium = VERSIONS["chromium"] if delivered else None
        if not delivered or not locators_verified:
            activation = Activation.UNKNOWN
        elif mutation_enabled:
            activation = Activation.ACTIVATED
        elif helper is not None and not variant and (before, after) != (MARKER, MARKER):
            activation = Activation.UNKNOWN
        else:
            activation = Activation.NOT_ACTIVATED

        def failure(step: str, message: str, stack: str) -> bool:
            if not (variant and delivered and locators_verified):
                return False
            frames = terminal_assertion_frames(message, stack)
            if site_edit is not None and site_edit.target.operator in {
                Operator.PLAYWRIGHT_INVERT,
                Operator.PLAYWRIGHT_LOCATOR,
                Operator.PLAYWRIGHT_INPUT,
                Operator.PLAYWRIGHT_WEAKEN,
            }:
                target = site_edit.target
                assertion_line = site_edit.assertion_line or site_edit.line
                installed = distribution("playwright")
                matcher_source = installed.locate_file("playwright/_impl/assertions.py")
                error_source = installed.locate_file("playwright/_impl/_assertions.py")
                return (
                    before == MARKER
                    and after is None
                    and f'  File "{capture.workspace / target.member}", line {assertion_line}, in {target.scope}'
                    in frames
                    and len(frames) >= 3
                    and frames[-2].startswith(f'  File "{matcher_source}", line ')
                    and frames[-2].endswith(", in _expect_impl")
                    and frames[-1].startswith(f'  File "{error_source}", line ')
                    and frames[-1].endswith(", in _record_soft_or_raise")
                )
            oracle = trial.oracle
            if oracle is None:
                return False
            expected_step = oracle.step
            if edit is not None and edit.target.operator is not Operator.GAUGE_SWAP:
                if (
                    edit.target.operator is not Operator.GAUGE_ARGUMENT
                    or expected_step != edit.target.site
                ):
                    return False
                index = trial.selection.steps.index(expected_step)
                expected_step = selection.steps[index]
            site = f'  File "{capture.workspace / oracle.member}", line {oracle.line}, in {oracle.function}'
            return (
                step == expected_step
                and message == oracle.failure
                and bool(frames)
                and frames[-1] == site
            )

        observed = normalize_gauge(
            capture,
            selection,
            target="/" + trial.probe.field,
            enabled=variant,
            activation=activation,
            chromium=chromium,
            target_failure=failure,
            expected_reads=expected_reads,
        )
        if site_edit is not None:
            reached = (
                observed.outcome is RunOutcome.PASS
                or observed.attribution is Attribution.TARGET_ASSERTION
            )
            if helper is not None:
                reached = (
                    reached
                    and before == MARKER
                    and (
                        after == MARKER
                        if observed.outcome is RunOutcome.PASS
                        else after is None
                    )
                )
            observed = replace(
                observed,
                activation=Activation.ACTIVATED
                if reached and delivered and locators_verified
                else Activation.UNKNOWN,
            )
        if mutation_enabled and observed.attribution is Attribution.TARGET_ASSERTION:
            observed = replace(observed, attribution=Attribution.RELEVANT_ASSERTION)
        if malformed:
            observed = replace(
                observed,
                report=ReportStatus.MALFORMED,
                outcome=RunOutcome.INFRA_ERROR,
                attribution=Attribution.UNKNOWN,
                detail="INVALID_BROWSER_EVIDENCE",
            )
        self.evidence.append(
            {
                "experiment_id": trial.row.id,
                "side": "variant" if variant else "control",
                "scenario": selection.name,
                "spec": trial.spec,
                "scenario_line": selection.line,
                "target": self.project.api_path + "#/" + trial.probe.field,
                "status": observed.detail,
                "report": observed.report,
                "outcome": observed.outcome,
                "attribution": observed.attribution,
                "activation": observed.activation,
                "exit": observed.exit_code,
                "browser": browser if delivered else None,
                **({"locators_verified": locators_verified} if locator_trial else {}),
                "edit": (
                    {
                        "member": edit.target.member,
                        "line": edit.line,
                        "original": edit.before,
                        "changed": edit.after,
                    }
                    if edit is not None
                    else None
                ),
            }
        )
        return observed
