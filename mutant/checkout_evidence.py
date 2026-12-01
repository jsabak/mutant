"""Normalize Gauge and browser captures for the fixed M1 checkout fixture."""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .classifier import Activation, Attribution, Baseline, ReportStatus, RunOutcome

SPEC = Path("specs/checkout.spec")
STEP_SOURCE = Path("step_impl/browser_checkout.py")
VISIT = "Visit the checkout in Chromium"
TOTAL = 'Displayed total is "90"'
GUARD = "Check the unrelated checkout precondition"
SUMMARY = "/api/summary"
UNREQUESTED = "/api/unrequested-summary"
READS = (("GET", "/", None), ("GET", SUMMARY, None))
CAPTURE_LIMIT = 256 * 1024
LIFECYCLE = (
    "suiteStart",
    "specStart",
    "scenarioStart",
    "scenarioEnd",
    "specEnd",
    "suiteEnd",
)


@dataclass(frozen=True)
class Selection:
    name: str
    line: int | None
    steps: tuple[str, ...]


@dataclass(frozen=True)
class Capture:
    workspace: Path
    exit_code: int | None
    report: bytes | None
    hooks: bytes | None
    browser: bytes | None
    requests: tuple[tuple[str, str, str | None], ...]
    process_timed_out: bool = False
    spec: Path = SPEC


@dataclass(frozen=True)
class Run:
    run_id: str
    scenario: str
    target: str
    mutation_enabled: bool
    report: ReportStatus
    outcome: RunOutcome
    activation: Activation
    attribution: Attribution
    chromium: str | None
    detail: str
    exit_code: int | None
    passing_hook_trace: bool
    requests_verified: bool


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return result


def _reject_constant(_value: str) -> None:
    raise ValueError("Non-finite JSON number")


def _object(raw: bytes) -> dict[str, Any]:
    value = json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=_unique_object,
        parse_constant=_reject_constant,
    )
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


def _records(raw: bytes) -> list[dict[str, Any]]:
    if len(raw) > CAPTURE_LIMIT:
        raise ValueError("Capture exceeds the parsing limit")
    return [_object(line) for line in raw.splitlines() if line.strip()]


def terminal_assertion_frames(message: str, stack: str) -> tuple[str, ...]:
    """Return frames only when the escaping exception is the reported assertion."""
    header = "Traceback (most recent call last):"
    _, separator, final_trace = stack.rpartition(header)
    if not separator:
        return ()
    frames, suffix, trailing = final_trace.rstrip().rpartition(
        "\nAssertionError: " + message.rstrip()
    )
    if not suffix or trailing:
        return ()
    return tuple(line for line in frames.splitlines() if line.startswith('  File "'))


def _browser_observation(
    capture: Capture,
    target: str,
    enabled: bool,
    normal_digest: str,
    changed_digest: str,
) -> tuple[Activation, str | None]:
    if capture.browser is None or capture.requests != READS:
        return Activation.UNKNOWN, None
    try:
        if len(capture.browser) > CAPTURE_LIMIT:
            return Activation.UNKNOWN, None
        data = _object(capture.browser)
    except (ValueError, RecursionError):
        return Activation.UNKNOWN, None
    chromium = data.get("chromium")
    if (
        not isinstance(chromium, str)
        or re.fullmatch(r"[0-9]{1,6}(\.[0-9]{1,6}){3}", chromium) is None
        or target not in {SUMMARY, UNREQUESTED}
        or data.get("mutation_target") != target
        or data.get("mutation_enabled") is not enabled
        or data.get("upstream_sha256") != normal_digest
        or data.get("browser_status") != "confirmed"
        or any(
            type(data.get(field)) is not int
            for field in ("mutation_matches", "mutation_applications", "browser_total")
        )
    ):
        return Activation.UNKNOWN, None
    actual = (
        data["mutation_matches"],
        data["mutation_applications"],
        data.get("browser_sha256"),
        data["browser_total"],
    )
    if enabled and target == SUMMARY:
        if actual == (1, 1, changed_digest, 100) and changed_digest != normal_digest:
            return Activation.ACTIVATED, chromium
    elif actual == (0, 0, normal_digest, 90):
        return Activation.NOT_ACTIVATED, chromium
    return Activation.UNKNOWN, chromium


def _path_is(value: object, expected: Path) -> bool:
    # Compare emitted paths lexically. A report never supplies a path to open.
    return isinstance(value, str) and Path(value) == expected


def _same_selection(
    start: dict[str, Any], end: dict[str, Any], spec: Path, selection: Selection
) -> bool:
    return (
        isinstance(start.get("id"), str)
        and bool(start["id"])
        and start["id"] == end.get("id")
        and all(
            event.get("name") == selection.name
            and type(event.get("line")) is int
            and event["line"] == selection.line
            and _path_is(event.get("filename"), spec)
            for event in (start, end)
        )
    )


def _run_status(
    capture: Capture,
    selection: Selection,
    activation: Activation,
    hooks: list[dict[str, Any]] | None,
    target_failure: Callable[[str, str, str], bool] | None,
    checkout_attribution: bool,
) -> tuple[ReportStatus, RunOutcome, Attribution, str]:
    incomplete = ReportStatus.INCOMPLETE, RunOutcome.INFRA_ERROR, Attribution.UNKNOWN
    if capture.process_timed_out:
        return (
            ReportStatus.INCOMPLETE,
            RunOutcome.TIMEOUT,
            Attribution.EXECUTION_ONLY,
            "RUNNER_TIMEOUT",
        )
    if capture.report is None:
        outcome = RunOutcome.INFRA_ERROR if capture.exit_code else RunOutcome.NOT_RUN
        return (
            ReportStatus.MISSING,
            outcome,
            Attribution.UNKNOWN,
            "REPORT_NOT_CAPTURED",
        )
    try:
        events = _records(capture.report)
        if hooks is None:
            raise ValueError("Invalid step hook")
        if any(not isinstance(event.get("type"), str) for event in events):
            raise ValueError("Native event type is missing")
    except (ValueError, RecursionError):
        return (
            ReportStatus.MALFORMED,
            RunOutcome.INFRA_ERROR,
            Attribution.UNKNOWN,
            "INVALID_CAPTURE",
        )

    life = [event for event in events if event["type"] in LIFECYCLE]
    if not any(event["type"] in {"scenarioStart", "scenarioEnd"} for event in life):
        if (
            capture.exit_code == 0
            and not hooks
            and any(
                event["type"] == "out"
                and event.get("message")
                == f'Warning: scenario name - "{selection.name}" not found'
                for event in events
            )
        ):
            return (
                ReportStatus.INCOMPLETE,
                RunOutcome.NOT_RUN,
                Attribution.UNKNOWN,
                "SCENARIO_NOT_SELECTED",
            )
        return (*incomplete, "NO_SCENARIO_EVENTS")
    if tuple(event["type"] for event in life) != LIFECYCLE:
        return (*incomplete, "INCOMPLETE_OR_MULTIPLE_EXECUTIONS")
    _, spec_start, start, end, spec_end, suite_end = life
    spec = capture.workspace / capture.spec
    if (
        not _same_selection(start, end, spec, selection)
        or not all(
            _path_is(event.get("filename"), spec) for event in (spec_start, spec_end)
        )
        or not isinstance(spec_start.get("id"), str)
        or not spec_start["id"]
        or any(event.get("parentId") != spec_start["id"] for event in (start, end))
        or spec_end.get("id") != spec_start["id"]
    ):
        return (*incomplete, "SCENARIO_IDENTITY_MISMATCH")

    result = end.get("result")
    if not isinstance(result, dict):
        return (
            ReportStatus.MALFORMED,
            RunOutcome.INFRA_ERROR,
            Attribution.UNKNOWN,
            "INVALID_RESULT",
        )
    status = result.get("status")
    if status == "skip":
        return (
            ReportStatus.COMPLETE,
            RunOutcome.SKIPPED,
            Attribution.NONE,
            "SCENARIO_SKIPPED",
        )
    if any(
        not isinstance(event.get("result"), dict)
        or event["result"].get("status") != status
        or event["result"].get("errors", []) != []
        for event in (spec_end, suite_end)
    ):
        return (*incomplete, "CONTRADICTORY_RUN_STATUS")
    seen = tuple(hook["step"] for hook in hooks)
    if (
        not hooks
        or seen != selection.steps[: len(seen)]
        or any(hook.get("scenario") != selection.name for hook in hooks)
        or any(hook["message"] for hook in hooks if not hook["failed"])
    ):
        return (*incomplete, "STEP_TRACE_MISMATCH")

    errors = result.get("errors", [])
    failures = [hook for hook in hooks if hook["failed"]]
    if (
        status == "pass"
        and capture.exit_code == 0
        and errors == []
        and not failures
        and seen == selection.steps
    ):
        return (
            ReportStatus.COMPLETE,
            RunOutcome.PASS,
            Attribution.NONE,
            "SCENARIO_PASSED",
        )
    if (
        status != "fail"
        or capture.exit_code != 1
        or len(failures) != 1
        or not hooks[-1]["failed"]
    ):
        return (*incomplete, "CONTRADICTORY_RUN_STATUS")
    if (
        not isinstance(errors, list)
        or len(errors) != 1
        or not isinstance(errors[0], dict)
    ):
        return (*incomplete, "FAILURE_NOT_CORROBORATED")
    (error,) = errors
    (failed,) = failures
    stack = error.get("stackTrace")
    message = error.get("message")
    if (
        error.get("text") != failed["step"]
        or message != failed["message"]
        or not isinstance(message, str)
        or not message
        or not isinstance(stack, str)
        or not stack
        or not any(
            _path_is(error.get("filename"), expected)
            for expected in (capture.spec, spec)
        )
    ):
        return (*incomplete, "FAILURE_NOT_CORROBORATED")
    if target_failure is not None and target_failure(failed["step"], message, stack):
        return (
            ReportStatus.COMPLETE,
            RunOutcome.ASSERTION_FAIL,
            Attribution.TARGET_ASSERTION,
            "TESTWARE_TARGET_ASSERTION_FAILED",
        )
    if not checkout_attribution:
        if terminal_assertion_frames(message, stack):
            return (
                ReportStatus.COMPLETE,
                RunOutcome.ASSERTION_FAIL,
                Attribution.UNKNOWN,
                "ASSERTION_UNATTRIBUTED",
            )
        return (
            ReportStatus.COMPLETE,
            RunOutcome.EXECUTION_FAIL,
            Attribution.EXECUTION_ONLY,
            "STEP_EXECUTION_FAILED",
        )
    return _failure(
        failed["step"], message, stack, capture.workspace / STEP_SOURCE, activation
    )


def _failure(
    step: str, message: str, stack: str, source: Path, activation: Activation
) -> tuple[ReportStatus, RunOutcome, Attribution, str]:
    lines = stack.rstrip().splitlines()
    if not lines:
        return (
            ReportStatus.INCOMPLETE,
            RunOutcome.INFRA_ERROR,
            Attribution.UNKNOWN,
            "FAILURE_NOT_CORROBORATED",
        )
    if step == VISIT and any(
        line.startswith("playwright._impl._errors.TimeoutError: ") for line in lines
    ):
        locator_timeout = (
            message.startswith("Locator.wait_for: Timeout 250ms exceeded.")
            and 'locator("#absent-timeout-probe")' in message
        )
        return (
            ReportStatus.COMPLETE,
            RunOutcome.TIMEOUT,
            Attribution.EXECUTION_ONLY,
            "CHECKOUT_LOCATOR_TIMEOUT" if locator_timeout else "PLAYWRIGHT_TIMEOUT",
        )
    frame_prefix = f'  File "{source}", line '
    if (
        step == GUARD
        and message == "Synthetic checkout precondition unavailable"
        and lines[-1] == f"RuntimeError: {message}"
        and any(
            line.startswith(frame_prefix) and line.endswith(", in check_precondition")
            for line in lines
        )
    ):
        return (
            ReportStatus.COMPLETE,
            RunOutcome.EXECUTION_FAIL,
            Attribution.EXECUTION_ONLY,
            "GUARD_PRECONDITION_FAILED",
        )
    if lines[-1].startswith("AssertionError: "):
        if (
            step == TOTAL
            and activation is Activation.ACTIVATED
            and message == "Expected displayed total 90, observed 100"
            and lines[-1] == f"AssertionError: {message}"
            and any(
                line.startswith(frame_prefix) and line.endswith(", in displayed_total")
                for line in lines
            )
        ):
            return (
                ReportStatus.COMPLETE,
                RunOutcome.ASSERTION_FAIL,
                Attribution.RELEVANT_ASSERTION,
                "TOTAL_ASSERTION_FAILED",
            )
        return (
            ReportStatus.COMPLETE,
            RunOutcome.ASSERTION_FAIL,
            Attribution.UNKNOWN,
            "ASSERTION_UNATTRIBUTED",
        )
    return (
        ReportStatus.COMPLETE,
        RunOutcome.EXECUTION_FAIL,
        Attribution.EXECUTION_ONLY,
        "STEP_EXECUTION_FAILED",
    )


def normalize(
    capture: Capture,
    selection: Selection,
    *,
    target: str,
    enabled: bool,
    normal_digest: str,
    changed_digest: str,
    target_failure: Callable[[str, str, str], bool] | None = None,
) -> Run:
    activation, chromium = _browser_observation(
        capture, target, enabled, normal_digest, changed_digest
    )
    return normalize_gauge(
        capture,
        selection,
        target=target,
        enabled=enabled,
        activation=activation,
        chromium=chromium,
        target_failure=target_failure,
        checkout_attribution=True,
    )


def normalize_gauge(
    capture: Capture,
    selection: Selection,
    *,
    target: str,
    enabled: bool,
    activation: Activation,
    chromium: str | None,
    target_failure: Callable[[str, str, str], bool] | None = None,
    checkout_attribution: bool = False,
    expected_reads: tuple[tuple[str, str, str | None], ...] = READS,
) -> Run:
    hooks: list[dict[str, Any]] | None
    try:
        hooks = _records(capture.hooks or b"")
        if any(
            not isinstance(hook.get("step"), str)
            or type(hook.get("failed")) is not bool
            or not isinstance(hook.get("message"), str)
            for hook in hooks
        ):
            hooks = None
    except (ValueError, RecursionError):
        hooks = None
    report, outcome, attribution, detail = _run_status(
        capture, selection, activation, hooks, target_failure, checkout_attribution
    )
    passing_hooks = bool(hooks) and hooks == [
        {"scenario": selection.name, "step": step, "failed": False, "message": ""}
        for step in selection.steps
    ]
    return Run(
        capture.workspace.name,
        selection.name,
        target,
        enabled,
        report,
        outcome,
        activation,
        attribution,
        chromium,
        detail,
        capture.exit_code,
        passing_hooks,
        capture.requests == expected_reads,
    )


def assess_baseline(controls: tuple[Run, ...]) -> Baseline:
    if not controls:
        return Baseline.NOT_RUN
    if (
        len(controls) < 2
        or len({run.run_id for run in controls}) != len(controls)
        or any(run.mutation_enabled for run in controls)
        or len({(run.scenario, run.target) for run in controls}) != 1
    ):
        return Baseline.FAILED
    completed = [run for run in controls if run.report is ReportStatus.COMPLETE]
    passes = [
        run
        for run in completed
        if (
            run.outcome is RunOutcome.PASS
            and run.activation is Activation.NOT_ACTIVATED
            and run.chromium is not None
        )
    ]
    if len(passes) == len(controls) and len({run.chromium for run in passes}) == 1:
        return Baseline.PASS
    if passes and any(
        run.outcome in {RunOutcome.ASSERTION_FAIL, RunOutcome.EXECUTION_FAIL}
        for run in completed
    ):
        return Baseline.FLAKY
    return Baseline.FAILED
