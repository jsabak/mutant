"""Verify the frozen M2 testware oracle with native Gauge and Chromium."""

import difflib
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, replace
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

from browser_spike import APP, SUMMARY, sha256
from classified_checkout import GUARDED_SELECTION, _decision, _read_capture
from gauge_spike import QUALITY, GaugeSpike
from vertical_spike import (
    APP_ORIGINAL,
    PLAYWRIGHT_SOURCE,
    SPEC,
    prepare_checkout,
    run_checkout,
    vertical_inputs,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mutant.checkout_evidence import (
    STEP_SOURCE,
    Capture,
    Run,
    Selection,
    assess_baseline,
    normalize,
    terminal_assertion_frames,
)
from mutant.classifier import (
    Activation,
    Attribution,
    Baseline,
    Decision,
    Disposition,
    RunOutcome,
)
from mutant.identity import canonical_id
from mutant.process import research_environment, run_bounded
from mutant.testware import Operator, Plan, Target, UnsupportedTestware, apply, plan
from mutant.workspace import checked_directory, read_member

GUARD = GUARDED_SELECTION.steps[1]
TOTAL = GUARDED_SELECTION.steps[2]
CHANGED_TOTAL = 'Displayed total is "100"'
EXERCISE_STEP = "Exercise Playwright checkout controls"
PLAYWRIGHT_SELECTION = Selection(
    "Playwright mutation exercise", 16, (GUARD, EXERCISE_STEP)
)
ENTERED = b"entered copied helper\n"
RETURNED = b"returned\n"


@dataclass(frozen=True)
class Trial:
    label: str
    target: Target
    control: Selection
    expected: Disposition


TRIALS = (
    Trial(
        "gauge-remove",
        Target(Operator.GAUGE_REMOVE, SPEC.as_posix(), GUARDED_SELECTION.name, GUARD),
        GUARDED_SELECTION,
        Disposition.SURVIVED,
    ),
    Trial(
        "gauge-argument",
        Target(
            Operator.GAUGE_ARGUMENT,
            SPEC.as_posix(),
            GUARDED_SELECTION.name,
            TOTAL,
            "100",
        ),
        GUARDED_SELECTION,
        Disposition.DETECTED,
    ),
    Trial(
        "playwright-remove",
        Target(
            Operator.PLAYWRIGHT_REMOVE,
            PLAYWRIGHT_SOURCE.as_posix(),
            "exercise_playwright",
            "#status",
        ),
        PLAYWRIGHT_SELECTION,
        Disposition.SURVIVED,
    ),
    Trial(
        "playwright-invert",
        Target(
            Operator.PLAYWRIGHT_INVERT,
            PLAYWRIGHT_SOURCE.as_posix(),
            "exercise_playwright",
            "#total",
        ),
        PLAYWRIGHT_SELECTION,
        Disposition.DETECTED,
    ),
)


def _read_sources(root: Path, originals: dict[Path, bytes]) -> dict[Path, bytes]:
    return {path: read_member(root, path.as_posix()) for path in originals}


def _selection(trial: Trial, edit: Plan) -> Selection:
    if edit.scenario_line is None:
        return trial.control
    steps = trial.control.steps
    if edit.target.operator is Operator.GAUGE_REMOVE:
        steps = tuple(step for step in steps if step != edit.target.site)
    else:
        steps = tuple(
            CHANGED_TOTAL if step == edit.target.site else step for step in steps
        )
    return Selection(trial.control.name, edit.scenario_line, steps)


def _collect(
    gauge: GaugeSpike,
    label: str,
    selection: Selection,
    inputs: dict[Path, bytes],
    *,
    edit: Plan | None = None,
    guard_fault: bool = False,
) -> Run:
    case = gauge.root / label
    if edit is not None and sha256(inputs[Path(edit.target.member)]) != edit.after:
        raise ValueError("Materialized testware differs from the planned variant")
    try:
        _, exit_code, _, requests = run_checkout(
            gauge,
            label,
            selection.name,
            mutate=False,
            variant=inputs,
            precondition_fault=guard_fault,
            parse_report=False,
            validate=True,
        )
    finally:
        if _read_sources(case, inputs) != inputs:
            raise RuntimeError(f"Copied source changed during {label}")
    before = _read_capture(case / "testware-before.txt")
    after = _read_capture(case / "testware-after.txt")

    def attest_failure(step: str, message: str, stack: str) -> bool:
        if edit is None:
            return False
        frames = terminal_assertion_frames(message, stack)
        if edit.target.operator is Operator.GAUGE_ARGUMENT:
            site = f'  File "{case / STEP_SOURCE}", line '
            return (
                step == CHANGED_TOTAL
                and message == "Expected displayed total 100, observed 90"
                and any(
                    line.startswith(site) and line.endswith(", in displayed_total")
                    for line in frames
                )
            )
        return (
            edit.target.operator is Operator.PLAYWRIGHT_INVERT
            and step == EXERCISE_STEP
            and before == ENTERED
            and after is None
            and tuple(line.rstrip() for line in message.splitlines()[:2])
            == ("Locator expected not to have text '90'", "Actual value: 90")
            and f'  File "{case / PLAYWRIGHT_SOURCE}", line {edit.line}, in exercise_playwright'
            in frames
        )

    digest = sha256(APP_ORIGINAL)
    raw = Capture(
        case,
        exit_code,
        _read_capture(case / "run.stdout.jsonl"),
        _read_capture(case / "steps.jsonl"),
        _read_capture(case / "browser.json"),
        tuple(requests),
    )
    observed = normalize(
        raw,
        selection,
        target=SUMMARY,
        enabled=False,
        normal_digest=digest,
        changed_digest=digest,
        target_failure=attest_failure,
    )
    passed = observed.outcome is RunOutcome.PASS
    targeted = observed.attribution is Attribution.TARGET_ASSERTION
    reached = passed or targeted
    if edit is not None:
        if edit.target.operator in {
            Operator.PLAYWRIGHT_REMOVE,
            Operator.PLAYWRIGHT_INVERT,
        }:
            reached = before == ENTERED and (after == RETURNED if passed else targeted)
        activated = reached and observed.activation is Activation.NOT_ACTIVATED
        observed = replace(
            observed,
            activation=Activation.ACTIVATED if activated else Activation.UNKNOWN,
        )
    elif selection == PLAYWRIGHT_SELECTION and (before, after) != (ENTERED, RETURNED):
        observed = replace(observed, activation=Activation.UNKNOWN)
    (case / "normalized.json").write_text(
        json.dumps(
            {
                **asdict(observed),
                "requests": requests,
                "plan_id": edit.id if edit else None,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return observed


def _cancel_active_run(gauge: GaugeSpike, variant: dict[Path, bytes]) -> None:
    label = "cancel-active-variant"
    case = gauge.root / label
    marker = case / "watchdog-ready.txt"
    wait = subprocess.Popen.wait
    interrupted = False

    def interrupt_after_delivery(
        process: subprocess.Popen[bytes], timeout: float | None = None
    ) -> int:
        nonlocal interrupted
        command = str(process.args)
        if not interrupted and (
            "_runner_gate.py" in command or "_linux_runner.py" in command
        ):
            end = time.monotonic() + 18
            while process.poll() is None and time.monotonic() < end:
                if marker.is_file() and marker.read_bytes() == b"browser-observed\n":
                    interrupted = True
                    raise KeyboardInterrupt
                time.sleep(0.05)
        return wait(process, timeout=timeout)

    try:
        with patch.object(subprocess.Popen, "wait", interrupt_after_delivery):
            run_checkout(
                gauge,
                label,
                PLAYWRIGHT_SELECTION.name,
                mutate=False,
                variant=variant,
                watchdog_probe=True,
                parse_report=False,
            )
    except KeyboardInterrupt:
        if not interrupted or _read_capture(case / "browser.json") is not None:
            raise RuntimeError(
                "Cancellation did not interrupt the active variant"
            ) from None
    else:
        raise RuntimeError("The live variant was not interrupted")
    finally:
        if _read_sources(case, variant) != variant:
            raise RuntimeError("Cancellation modified the variant inputs")
    (case / "cancellation.json").write_text(
        '{"trigger":"KeyboardInterrupt after native browser delivery","cleanup_verified":true}\n',
        encoding="utf-8",
    )


def _evaluate(
    root: Path, fixture: dict[Path, bytes], app: dict[str, bytes], *, diagnostics: bool
) -> list[tuple[str, str, Decision]]:
    source = root / "original"
    source.mkdir()
    trials = root / "trials"
    trials.mkdir()
    gauge = GaugeSpike(trials, process_runner=run_bounded)
    gauge.env = research_environment(gauge.env)
    if sys.platform == "linux":
        local_libs = QUALITY / "linux/browser-libs/usr/lib/x86_64-linux-gnu"
        if local_libs.exists():
            gauge.env["LD_LIBRARY_PATH"] = str(checked_directory(local_libs))
    for path, body in fixture.items():
        target = source / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
    originals = _read_sources(source, fixture)
    native_version = run_bounded(
        [str(gauge.executable), "--version"], trials, gauge.env, True, 8
    )
    if (
        native_version.returncode != 0
        or b"Gauge version: 1.6.35" not in native_version.stdout.splitlines()
        or b"python (0.5.1)" not in native_version.stdout.splitlines()
    ):
        raise RuntimeError(
            "The installed Gauge CLI or Python plugin differs from the oracle"
        )
    inputs = {
        "application": {name: sha256(body) for name, body in app.items()},
        "testware": {path.as_posix(): sha256(body) for path, body in originals.items()},
        "versions": {
            "python": platform.python_version(),
            "gauge": "1.6.35",
            "gauge_python": version("getgauge"),
            "playwright": version("playwright"),
        },
        "fixture": "checkout-testware-v1",
    }
    fingerprint = canonical_id(inputs)
    (root / "inputs.json").write_text(
        json.dumps({"fingerprint": fingerprint, **inputs}, indent=2) + "\n",
        encoding="utf-8",
    )
    plans = sorted(
        (
            (plan(trial.target, originals[Path(trial.target.member)]), trial)
            for trial in TRIALS
        ),
        key=lambda pair: pair[0].id,
    )
    controls: dict[Selection, tuple[Run, ...]] = {}
    semantic = []
    try:
        with (root / "verdicts.jsonl").open("x", encoding="utf-8") as evidence:
            for edit, trial in plans:
                if trial.control not in controls:
                    controls[trial.control] = tuple(
                        _collect(
                            gauge,
                            f"{trial.label}-control-{i}",
                            trial.control,
                            originals,
                        )
                        for i in (1, 2)
                    )
                matched = controls[trial.control]
                baseline = assess_baseline(matched)
                if baseline is not Baseline.PASS:
                    raise RuntimeError(
                        f"Invalid matched controls for {trial.label}: {matched}"
                    )
                member = Path(edit.target.member)
                variant = {**originals, member: apply(edit, originals[member])}
                candidate = _collect(
                    gauge, trial.label, _selection(trial, edit), variant, edit=edit
                )
                if candidate.chromium != matched[0].chromium:
                    raise RuntimeError("Control and variant browser versions differ")
                family = "spec" if edit.scenario_line is not None else "test_code"
                decision = _decision(baseline, candidate)
                experiment = canonical_id(
                    {
                        "inputs": fingerprint,
                        "edit": edit.id,
                        "scenario": asdict(trial.control),
                        "family": family,
                        "chromium": matched[0].chromium,
                    }
                )
                semantic.append((experiment, edit.id, decision))
                row = json.dumps(
                    {
                        "case": trial.label,
                        "family": family,
                        "plan_id": experiment,
                        "edit_id": edit.id,
                        "inputs": fingerprint,
                        "target": asdict(edit.target),
                        "original_sha256": edit.before,
                        "variant_sha256": edit.after,
                        "line": edit.line,
                        "scenario_line": _selection(trial, edit).line,
                        "controls": [asdict(run) for run in matched],
                        "candidate": asdict(candidate),
                        "decision": asdict(decision),
                    }
                )
                evidence.write(row + "\n")
                evidence.flush()
                print(row, flush=True)
                (gauge.root / trial.label / "planned.diff").write_text(
                    "".join(
                        difflib.unified_diff(
                            originals[member].decode().splitlines(keepends=True),
                            variant[member].decode().splitlines(keepends=True),
                            f"original/{member.as_posix()}",
                            f"variant/{member.as_posix()}",
                        )
                    ),
                    encoding="utf-8",
                )
                if decision.disposition is not trial.expected:
                    raise RuntimeError(
                        f"Unexpected M2 verdict for {trial.label}: {decision}"
                    )
                if diagnostics and edit.target.operator is Operator.PLAYWRIGHT_REMOVE:
                    evidence.write(
                        json.dumps(
                            _test_action_shadow(
                                gauge, trial.control, originals, variant, edit
                            )
                        )
                        + "\n"
                    )
                if diagnostics and edit.target.operator is Operator.PLAYWRIGHT_INVERT:
                    earlier = _collect(
                        gauge,
                        "inversion-not-reached",
                        trial.control,
                        variant,
                        edit=edit,
                        guard_fault=True,
                    )
                    blocked = _decision(baseline, earlier)
                    if (
                        blocked.disposition is not Disposition.INCONCLUSIVE
                        or earlier.detail != "GUARD_PRECONDITION_FAILED"
                    ):
                        raise RuntimeError(
                            f"Non-target failure received unexpected evidence: {earlier}"
                        )
                    evidence.write(
                        json.dumps(
                            {
                                "case": "inversion-not-reached",
                                "diagnostic": True,
                                "candidate": asdict(earlier),
                                "decision": asdict(blocked),
                            }
                        )
                        + "\n"
                    )
                    _cancel_active_run(gauge, variant)
        if diagnostics:
            _validate_negative(gauge, originals)
    finally:
        (root / "runner-invocations.json").write_text(
            json.dumps(gauge.results, indent=2) + "\n",
            encoding="utf-8",
        )
        if _read_sources(source, fixture) != fixture:
            raise RuntimeError("Independent original source tree changed")
    return semantic


def _test_action_shadow(
    gauge: GaugeSpike,
    scenario: Selection,
    originals: dict[Path, bytes],
    variant: dict[Path, bytes],
    edit: Plan,
) -> dict[str, object]:
    try:
        _collect(gauge, "unapplied-plan", scenario, originals, edit=edit)
    except ValueError as error:
        if str(error) != "Materialized testware differs from the planned variant":
            raise
    else:
        raise RuntimeError("A deletion plan was accepted for the original source")
    shadow = prepare_checkout(gauge, "shadow-original", originals)

    def run_shadow(
        argv: list[str], cwd: Path, env: dict[str, str], capture: bool, timeout: float
    ) -> subprocess.CompletedProcess[bytes]:
        overridden = {**env, "PYTHONPATH": str(shadow) + os.pathsep + env["PYTHONPATH"]}
        return run_bounded(argv, cwd, overridden, capture, timeout)

    gauge.process_runner = run_shadow
    try:
        candidate = _collect(
            gauge, "shadowed-action-helper", scenario, variant, edit=edit
        )
    finally:
        gauge.process_runner = run_bounded
    decision = _decision(Baseline.PASS, candidate)
    if (
        decision.disposition is not Disposition.INCONCLUSIVE
        or candidate.activation is not Activation.UNKNOWN
    ):
        raise RuntimeError(
            "The foreign Playwright helper produced a conclusive verdict"
        )
    if b"The Playwright helper was loaded outside the run workspace" not in (
        _read_capture(gauge.root / "shadowed-action-helper" / "steps.jsonl") or b""
    ):
        raise RuntimeError("The native shadow probe did not exercise the origin guard")
    return {
        "case": "shadowed-action-helper",
        "diagnostic": True,
        "candidate": asdict(candidate),
        "decision": asdict(decision),
    }


def _validate_negative(gauge: GaugeSpike, originals: dict[Path, bytes]) -> None:
    unbound = originals[SPEC].replace(TOTAL.encode(), b"Unknown checkout step", 1)
    case = prepare_checkout(gauge, "unbound-spec", {**originals, SPEC: unbound})
    gauge.validate(case, invalid=True)
    unsupported = Target(
        Operator.PLAYWRIGHT_INVERT,
        PLAYWRIGHT_SOURCE.as_posix(),
        "exercise_playwright",
        "#total",
    )
    source = originals[PLAYWRIGHT_SOURCE]
    try:
        plan(unsupported, source.replace(b"to_have_text", b"to_have_value"))
    except UnsupportedTestware as error:
        (gauge.root / "unsupported.json").write_text(
            json.dumps({"disposition": "UNSUPPORTED", "reason": str(error)}) + "\n",
            encoding="utf-8",
        )
    else:
        raise RuntimeError("An unsupported matcher produced a plan")
    try:
        apply(plan(unsupported, source), source + b"\n")
    except ValueError:
        (gauge.root / "stale-plan.json").write_text(
            '{"disposition":"INVALID","reason":"stale source digest"}\n',
            encoding="utf-8",
        )
    else:
        raise RuntimeError("The stale source fingerprint was accepted")


def main() -> None:
    if version("getgauge") != "0.5.1" or version("playwright") != "1.51.0":
        raise RuntimeError("Use the pinned Gauge and Playwright research environment")
    fixture = vertical_inputs()
    app = {name: read_member(APP, name) for name in ("summary.json", "index.html")}
    if app["summary.json"] != APP_ORIGINAL:
        raise RuntimeError("Application differs from the frozen oracle")
    QUALITY.mkdir(exist_ok=True)
    root = Path(
        tempfile.mkdtemp(prefix="multilayer-checkout-", dir=checked_directory(QUALITY))
    )
    print(f"Artifacts: {root.relative_to(QUALITY.parent).as_posix()}", flush=True)
    try:
        results = []
        for i in (1, 2):
            isolated = root / f"root-{i}"
            isolated.mkdir()
            results.append(_evaluate(isolated, fixture, app, diagnostics=i == 1))
        if results[0] != results[1]:
            raise RuntimeError(
                "Independent roots did not reproduce plans and decisions"
            )
        (root / "reproduced.json").write_text(
            json.dumps(
                [
                    {"plan_id": identity, "edit_id": edit, **asdict(decision)}
                    for identity, edit, decision in results[0]
                ],
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    finally:
        if vertical_inputs() != fixture or any(
            read_member(APP, name) != body for name, body in app.items()
        ):
            raise RuntimeError("The original testware or application source changed")


if __name__ == "__main__":
    main()
