"""Verify raw outcomes for the fixed M1 negative checkout cases."""

import json
import tempfile
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path

from browser_spike import APP, SUMMARY, UNREQUESTED_SUMMARY, sha256
from gauge_spike import QUALITY, SPEC, GaugeSpike, fixture_hashes
from vertical_spike import (
    APP_MUTANT,
    APP_ORIGINAL,
    EFFECTIVE,
    FAILURE,
    STATUS,
    TOTAL,
    VISIT,
    WEAK,
    run_checkout,
    vertical_inputs,
)

GUARDED = "Guarded browser total"
PRECONDITION = "Check the unrelated checkout precondition"
FAULT = "Synthetic checkout precondition unavailable"
TIMEOUT = "Locator.wait_for: Timeout 250ms exceeded"


@dataclass(frozen=True)
class Trial:
    name: str
    scenario: str = EFFECTIVE
    line: int | None = 3
    mutate: bool = False
    target: str = SUMMARY
    precondition_fault: bool = False
    capture_report: bool = True
    timeout_probe: bool = False
    total: int | None = 90
    steps: tuple[tuple[str, bool], ...] = ((VISIT, False), (TOTAL, False))
    error: str = ""


TRIALS = (
    Trial("unmatched-route", mutate=True, target=UNREQUESTED_SUMMARY),
    Trial(
        "guarded-control",
        scenario=GUARDED,
        line=11,
        steps=((VISIT, False), (PRECONDITION, False), (TOTAL, False)),
    ),
    Trial(
        "failed-baseline",
        scenario=GUARDED,
        line=11,
        precondition_fault=True,
        steps=((VISIT, False), (PRECONDITION, True)),
        error=FAULT,
    ),
    Trial(
        "missing-baseline",
        scenario="Missing baseline scenario",
        line=None,
        total=None,
        steps=(),
    ),
    Trial(
        "unrelated-failure",
        scenario=GUARDED,
        line=11,
        mutate=True,
        precondition_fault=True,
        total=100,
        steps=((VISIT, False), (PRECONDITION, True)),
        error=FAULT,
    ),
    Trial(
        "guarded-mutant",
        scenario=GUARDED,
        line=11,
        mutate=True,
        total=100,
        steps=((VISIT, False), (PRECONDITION, False), (TOTAL, True)),
        error=FAILURE,
    ),
    Trial("missing-report", capture_report=False),
    Trial(
        "missing-report-activated",
        scenario=WEAK,
        line=7,
        mutate=True,
        capture_report=False,
        total=100,
        steps=((VISIT, False), (STATUS, False)),
    ),
    Trial(
        "browser-timeout",
        mutate=True,
        timeout_probe=True,
        total=None,
        steps=((VISIT, True),),
        error=TIMEOUT,
    ),
)


def matches_error(trial: Trial, message: str) -> bool:
    if trial.timeout_probe:
        return message.startswith(f"{trial.error}.")
    return message == trial.error


def verify_trial(gauge: GaugeSpike, trial: Trial, originals: dict[Path, bytes]) -> None:
    case, exit_code, events, requests = run_checkout(
        gauge,
        trial.name,
        trial.scenario,
        mutate=trial.mutate,
        target=trial.target,
        precondition_fault=trial.precondition_fault,
        capture_report=trial.capture_report,
        timeout_probe=trial.timeout_probe,
    )
    if exit_code != int(bool(trial.error)):
        raise RuntimeError(f"Unexpected Gauge exit in {trial.name}: {exit_code}")
    if (case / "run.stdout.jsonl").is_file() != trial.capture_report:
        raise RuntimeError(f"Unexpected report availability in {trial.name}")

    scenario_events = [
        e for e in events if e["type"] in {"scenarioStart", "scenarioEnd"}
    ]
    if trial.capture_report and trial.line is not None:
        if (
            [event["type"] for event in scenario_events]
            != ["scenarioStart", "scenarioEnd"]
            or any(
                (e["name"], e["line"]) != (trial.scenario, trial.line)
                or Path(e["filename"]).resolve() != (case / SPEC).resolve()
                for e in scenario_events
            )
            or scenario_events[0]["id"] != scenario_events[1]["id"]
        ):
            raise RuntimeError(f"Unexpected selected scenario in {trial.name}")
        result = scenario_events[1]["result"]
        errors = result.get("errors", [])
        if trial.error:
            if (
                result["status"] != "fail"
                or len(errors) != 1
                or errors[0]["text"] != trial.steps[-1][0]
                or not matches_error(trial, errors[0]["message"])
            ):
                raise RuntimeError(
                    f"Unexpected failure origin in {trial.name}: {errors}"
                )
            if trial.timeout_probe and (
                "playwright._impl._errors.TimeoutError:" not in errors[0]["stackTrace"]
                or "#absent-timeout-probe" not in errors[0]["message"]
            ):
                raise RuntimeError(
                    "The failure did not originate from the Playwright timeout probe"
                )
            if trial.error == FAULT:
                stack = errors[0]["stackTrace"].rstrip()
                if "in check_precondition\n" not in stack or not stack.endswith(
                    f"RuntimeError: {FAULT}"
                ):
                    raise RuntimeError("The failure did not originate from the guard")
        elif result["status"] != "pass" or errors:
            raise RuntimeError(f"Expected a passing scenario in {trial.name}")
    elif scenario_events:
        raise RuntimeError(f"Unexpected scenario events in {trial.name}")
    elif trial.line is None and not any(
        e.get("message") == f'Warning: scenario name - "{trial.scenario}" not found'
        for e in events
    ):
        raise RuntimeError("Gauge did not identify the missing scenario selection")

    step_path = case / "steps.jsonl"
    if step_path.is_file() != bool(trial.steps):
        raise RuntimeError(f"Unexpected step evidence availability in {trial.name}")
    steps = (
        [
            json.loads(line)
            for line in step_path.read_text(encoding="utf-8").splitlines()
        ]
        if trial.steps
        else []
    )
    if [(s["scenario"], s["step"], s["failed"]) for s in steps] != [
        (trial.scenario, step, failed) for step, failed in trial.steps
    ]:
        raise RuntimeError(f"Unexpected step history in {trial.name}: {steps}")
    if trial.error and not matches_error(trial, steps[-1]["message"]):
        raise RuntimeError(
            f"The hook did not corroborate the Gauge failure in {trial.name}"
        )

    browser_path = case / "browser.json"
    if browser_path.is_file() != (trial.total is not None):
        raise RuntimeError(f"Unexpected completed browser evidence in {trial.name}")
    observed = None
    if trial.total is not None:
        observed = json.loads(browser_path.read_text(encoding="utf-8"))
        changed = trial.total == 100
        expected = {
            "browser_total": trial.total,
            "browser_status": "confirmed",
            "upstream_sha256": sha256(APP_ORIGINAL),
            "browser_sha256": sha256(APP_MUTANT if changed else APP_ORIGINAL),
            "mutation_enabled": trial.mutate,
            "mutation_target": trial.target,
            "mutation_matches": int(changed),
            "mutation_applications": int(changed),
        }
        if any(observed.get(key) != value for key, value in expected.items()):
            raise RuntimeError(
                f"Unexpected browser evidence in {trial.name}: {observed}"
            )
    if requests != (
        [] if trial.line is None else [("GET", "/", None), ("GET", SUMMARY, None)]
    ):
        raise RuntimeError(f"Unexpected fixture requests in {trial.name}: {requests}")
    if any((case / path).read_bytes() != body for path, body in originals.items()):
        raise RuntimeError(
            f"An experiment edited its copied Gauge source in {trial.name}"
        )

    print(
        json.dumps(
            {
                **gauge.results[-1],
                "report_captured": trial.capture_report,
                "scenario_event_count": len(scenario_events),
                "steps": steps,
                "browser": observed,
                "requests": requests,
            }
        ),
        flush=True,
    )


def main() -> None:
    if version("getgauge") != "0.5.1":
        raise RuntimeError("Use the pinned offline Gauge runner environment")
    if (APP / "summary.json").read_bytes() != APP_ORIGINAL:
        raise RuntimeError("The fixed response differs from the frozen oracle")
    before = fixture_hashes()
    originals = vertical_inputs()
    QUALITY.mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="vertical-negative-", dir=QUALITY))
    print(f"Artifacts: {root.relative_to(QUALITY.parent).as_posix()}", flush=True)
    gauge = GaugeSpike(root)
    try:
        for trial in TRIALS:
            verify_trial(gauge, trial, originals)
    finally:
        if fixture_hashes() != before or vertical_inputs() != originals:
            raise RuntimeError("The original application or Gauge sources changed")


if __name__ == "__main__":
    main()
