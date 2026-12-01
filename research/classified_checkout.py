"""Run, normalize and classify fresh M1 checkout experiments."""

import json
import stat
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass, replace
from importlib.metadata import version
from pathlib import Path

from browser_spike import APP, SUMMARY, UNREQUESTED_SUMMARY, sha256
from gauge_spike import QUALITY, GaugeSpike, fixture_hashes
from vertical_spike import (
    APP_MUTANT,
    APP_ORIGINAL,
    EFFECTIVE,
    STATUS,
    TOTAL,
    VISIT,
    WEAK,
    run_checkout,
    vertical_inputs,
)

# The established research commands run directly from their source directory.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mutant.checkout_evidence import (
    CAPTURE_LIMIT,
    Capture,
    Run,
    Selection,
    assess_baseline,
    normalize,
)
from mutant.classifier import (
    Activation,
    Attribution,
    Baseline,
    Decision,
    Disposition,
    Evidence,
    PlanValidity,
    Reason,
    ReportStatus,
    RunOutcome,
    classify,
)
from mutant.process import research_environment, run_bounded
from mutant.workspace import checked_directory, is_reparse

EFFECTIVE_SELECTION = Selection(EFFECTIVE, 3, (VISIT, TOTAL))
WEAK_SELECTION = Selection(WEAK, 7, (VISIT, STATUS))
GUARDED_SELECTION = Selection(
    "Guarded browser total",
    11,
    (VISIT, "Check the unrelated checkout precondition", TOTAL),
)
ABSENT_SELECTION = Selection("Missing baseline scenario", None, ())


@dataclass(frozen=True)
class Acquisition:
    capture_report: bool = True
    guard_fault: bool = False
    browser_timeout: bool = False
    watchdog: bool = False


NORMAL = Acquisition()
REPORT_LOSS = Acquisition(capture_report=False)
GUARD_FAULT = Acquisition(guard_fault=True)
TIMEOUT = Acquisition(browser_timeout=True)
WATCHDOG = Acquisition(watchdog=True)


@dataclass(frozen=True)
class Trial:
    label: str
    selection: Selection
    expected: Decision
    target: str = SUMMARY
    control: Acquisition = NORMAL
    mutant: Acquisition | None = NORMAL
    inspect_faulted_baseline: bool = False
    control_detail: str | None = None
    expected_probe: tuple[Activation, str] | None = None


FAILED_BASELINE = Decision(Disposition.BASELINE_FAILED, Reason.BASELINE_FAILED)

TRIALS = (
    Trial(
        "effective-mutant",
        EFFECTIVE_SELECTION,
        Decision(Disposition.DETECTED, Reason.ATTRIBUTED_ASSERTION),
    ),
    Trial(
        "weak-mutant",
        WEAK_SELECTION,
        Decision(Disposition.SURVIVED, Reason.CONFIRMED_PASS),
    ),
    Trial(
        "guarded-mutant",
        GUARDED_SELECTION,
        Decision(Disposition.DETECTED, Reason.ATTRIBUTED_ASSERTION),
    ),
    Trial(
        "unmatched-route",
        EFFECTIVE_SELECTION,
        Decision(Disposition.NOT_EXERCISED, Reason.NO_ACTIVATION),
        target=UNREQUESTED_SUMMARY,
    ),
    Trial(
        "failed-baseline",
        GUARDED_SELECTION,
        FAILED_BASELINE,
        control=GUARD_FAULT,
        mutant=None,
        control_detail="GUARD_PRECONDITION_FAILED",
    ),
    Trial(
        "missing-baseline",
        ABSENT_SELECTION,
        FAILED_BASELINE,
        mutant=None,
        control_detail="SCENARIO_NOT_SELECTED",
    ),
    Trial(
        "missing-report-control",
        EFFECTIVE_SELECTION,
        FAILED_BASELINE,
        control=REPORT_LOSS,
        mutant=None,
        control_detail="REPORT_NOT_CAPTURED",
    ),
    Trial(
        "unrelated-failure-matched-fault",
        GUARDED_SELECTION,
        FAILED_BASELINE,
        control=GUARD_FAULT,
        mutant=GUARD_FAULT,
        inspect_faulted_baseline=True,
        expected_probe=(Activation.ACTIVATED, "GUARD_PRECONDITION_FAILED"),
    ),
    Trial(
        "unrelated-failure-probe",
        GUARDED_SELECTION,
        Decision(Disposition.INCONCLUSIVE, Reason.UNATTRIBUTED_FAILURE),
        mutant=GUARD_FAULT,
        expected_probe=(Activation.ACTIVATED, "GUARD_PRECONDITION_FAILED"),
    ),
    Trial(
        "missing-report-activated",
        WEAK_SELECTION,
        Decision(Disposition.INCONCLUSIVE, Reason.REPORT_MISSING),
        mutant=REPORT_LOSS,
        expected_probe=(Activation.ACTIVATED, "REPORT_NOT_CAPTURED"),
    ),
    Trial(
        "browser-timeout",
        EFFECTIVE_SELECTION,
        Decision(Disposition.INCONCLUSIVE, Reason.RUN_INCOMPLETE),
        mutant=TIMEOUT,
        expected_probe=(Activation.UNKNOWN, "CHECKOUT_LOCATOR_TIMEOUT"),
    ),
    Trial(
        "runner-timeout",
        EFFECTIVE_SELECTION,
        Decision(Disposition.INCONCLUSIVE, Reason.REPORT_INCOMPLETE),
        mutant=WATCHDOG,
        expected_probe=(Activation.UNKNOWN, "RUNNER_TIMEOUT"),
    ),
)


def _read_capture(path: Path) -> bytes | None:
    checked_directory(path.parent)
    try:
        entry = path.lstat()
        if not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1 or is_reparse(entry):
            raise ValueError(f"Unsafe evidence file type for {path.name}")
        with path.open("rb") as stream:
            return stream.read(CAPTURE_LIMIT + 1)
    except FileNotFoundError:
        return None


def _collect(
    gauge: GaugeSpike,
    label: str,
    trial: Trial,
    acquisition: Acquisition,
    *,
    enabled: bool,
    originals: dict[Path, bytes],
) -> Run:
    workspace = gauge.root / label
    timed_out = False
    try:
        case, exit_code, _, requests = run_checkout(
            gauge,
            label,
            trial.selection.name,
            mutate=enabled,
            target=trial.target,
            capture_report=acquisition.capture_report,
            parse_report=False,
            precondition_fault=acquisition.guard_fault,
            timeout_probe=acquisition.browser_timeout,
            watchdog_probe=acquisition.watchdog,
        )
    except subprocess.TimeoutExpired as error:
        case, exit_code, requests = workspace, None, []
        timed_out = True
        if error.stdout is not None:
            (case / "run.stdout.jsonl").write_bytes(error.stdout)
        if error.stderr is not None:
            (case / "run.stderr.txt").write_bytes(error.stderr)
    if case != workspace or any(
        (case / path).read_bytes() != body for path, body in originals.items()
    ):
        raise RuntimeError(f"Copied Gauge source changed in {label}")
    if acquisition.watchdog and (
        not timed_out
        or _read_capture(case / "watchdog-ready.txt") != b"browser-observed\n"
    ):
        raise RuntimeError("The watchdog did not interrupt the active browser probe")
    raw = Capture(
        workspace,
        exit_code,
        _read_capture(case / "run.stdout.jsonl"),
        _read_capture(case / "steps.jsonl"),
        _read_capture(case / "browser.json"),
        tuple(requests),
        timed_out,
    )
    run = normalize(
        raw,
        trial.selection,
        target=trial.target,
        enabled=enabled,
        normal_digest=sha256(APP_ORIGINAL),
        changed_digest=sha256(APP_MUTANT),
    )
    (workspace / "normalized.json").write_text(
        json.dumps(
            {
                **asdict(run),
                "requests": requests,
                "acquisition": asdict(acquisition),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return run


def _decision(baseline: Baseline, candidate: Run | None) -> Decision:
    return classify(
        Evidence(
            plan=PlanValidity.VALID,
            baseline=baseline,
            report=candidate.report if candidate else ReportStatus.MISSING,
            activation=candidate.activation if candidate else Activation.UNKNOWN,
            outcome=candidate.outcome if candidate else RunOutcome.NOT_RUN,
            attribution=candidate.attribution if candidate else Attribution.NONE,
        )
    )


def main() -> None:
    if version("getgauge") != "0.5.1" or version("playwright") != "1.51.0":
        raise RuntimeError("Use the pinned Gauge and Playwright research environment")
    if (APP / "summary.json").read_bytes() != APP_ORIGINAL:
        raise RuntimeError("The fixed response differs from the frozen oracle")
    original_hashes, originals = fixture_hashes(), vertical_inputs()
    QUALITY.mkdir(exist_ok=True)
    root = Path(
        tempfile.mkdtemp(prefix="classified-checkout-", dir=checked_directory(QUALITY))
    )
    print(f"Artifacts: {root.relative_to(QUALITY.parent).as_posix()}", flush=True)
    gauge = GaugeSpike(root, process_runner=run_bounded)
    gauge.env = research_environment(gauge.env)
    if sys.platform == "linux":
        local_libs = QUALITY / "linux/browser-libs/usr/lib/x86_64-linux-gnu"
        if local_libs.exists():
            gauge.env["LD_LIBRARY_PATH"] = str(checked_directory(local_libs))
    cached: dict[tuple[Selection, str, Acquisition], tuple[Run, ...]] = {}
    try:
        with (root / "verdicts.jsonl").open("x", encoding="utf-8") as evidence:
            for trial in TRIALS:
                key = trial.selection, trial.target, trial.control
                if key not in cached:
                    cached[key] = tuple(
                        _collect(
                            gauge,
                            f"{trial.label}-control-{i}",
                            trial,
                            trial.control,
                            enabled=False,
                            originals=originals,
                        )
                        for i in (1, 2)
                    )
                controls = cached[key]
                baseline = assess_baseline(controls)
                candidate = None
                if trial.mutant is not None and (
                    baseline is Baseline.PASS or trial.inspect_faulted_baseline
                ):
                    candidate = _collect(
                        gauge,
                        trial.label,
                        trial,
                        trial.mutant,
                        enabled=True,
                        originals=originals,
                    )
                    if (
                        baseline is Baseline.PASS
                        and candidate.chromium is not None
                        and candidate.chromium != controls[0].chromium
                    ):
                        candidate = replace(
                            candidate,
                            activation=Activation.UNKNOWN,
                            detail="BROWSER_VERSION_MISMATCH",
                        )
                decision = _decision(baseline, candidate)
                diagnostic = (
                    trial.inspect_faulted_baseline
                    or trial.mutant is not None
                    and trial.mutant != trial.control
                )
                if diagnostic and decision.disposition not in {
                    Disposition.INCONCLUSIVE,
                    Disposition.BASELINE_FAILED,
                    Disposition.FLAKY,
                }:
                    raise RuntimeError(
                        f"Diagnostic trial produced a conclusive verdict: {trial.label}"
                    )
                if trial.expected_probe and (
                    candidate is None
                    or (candidate.activation, candidate.detail) != trial.expected_probe
                ):
                    raise RuntimeError(
                        f"Unexpected diagnostic evidence for {trial.label}"
                    )
                if trial.mutant == TIMEOUT and (
                    candidate is None or not candidate.requests_verified
                ):
                    raise RuntimeError(
                        "The timeout probe did not make the expected fixture requests"
                    )
                report_loss_runs = controls if trial.control == REPORT_LOSS else ()
                if trial.mutant == REPORT_LOSS and candidate is not None:
                    report_loss_runs += (candidate,)
                if any(
                    run.exit_code != 0 or not run.passing_hook_trace
                    for run in report_loss_runs
                ):
                    raise RuntimeError(
                        f"Lost-report trial did not have independent passing evidence: {trial.label}"
                    )
                row = json.dumps(
                    {
                        "case": trial.label,
                        "baseline": baseline,
                        "diagnostic": diagnostic,
                        "controls": [asdict(run) for run in controls],
                        "candidate": asdict(candidate) if candidate else None,
                        "decision": asdict(decision),
                    }
                )
                evidence.write(row + "\n")
                evidence.flush()
                print(row, flush=True)
                if decision != trial.expected:
                    raise RuntimeError(
                        f"Unexpected verdict for {trial.label}: {decision}"
                    )
                if trial.control_detail and any(
                    run.detail != trial.control_detail for run in controls
                ):
                    raise RuntimeError(f"Unexpected control evidence for {trial.label}")
    finally:
        (root / "runner-invocations.json").write_text(
            json.dumps(gauge.results, indent=2) + "\n", encoding="utf-8"
        )
        if fixture_hashes() != original_hashes or vertical_inputs() != originals:
            raise RuntimeError("The original application or Gauge sources changed")


if __name__ == "__main__":
    main()
