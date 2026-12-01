"""Contract cases for the fixed Gauge and browser capture format."""

import json
import unittest
from dataclasses import replace
from pathlib import Path

from mutant.checkout_evidence import (
    CAPTURE_LIMIT,
    Capture,
    Selection,
    assess_baseline,
    normalize,
    terminal_assertion_frames,
)
from mutant.classifier import (
    Activation,
    Attribution,
    Baseline,
    ReportStatus,
    RunOutcome,
)

MUTANT = Path.cwd() / "capture" / "mutant"
VISIT = "Visit the checkout in Chromium"
TOTAL_ASSERTION = 'Displayed total is "90"'
EXPECTED = Selection("Effective browser total", 3, (VISIT, TOTAL_ASSERTION))
NORMAL_DIGEST = "1" * 64
CHANGED_DIGEST = "2" * 64
READS = (("GET", "/", None), ("GET", "/api/summary", None))


def json_bytes(value: object) -> bytes:
    return json.dumps(value).encode("utf-8")


def jsonl(*rows: dict[str, object]) -> bytes:
    return b"\n".join(json_bytes(row) for row in rows) + b"\n"


def browser_record(
    *, enabled: bool = True, target: str = "/api/summary"
) -> dict[str, object]:
    changed = enabled and target == "/api/summary"
    return {
        "chromium": "134.0.6998.35",
        "mutation_enabled": enabled,
        "mutation_target": target,
        "upstream_sha256": NORMAL_DIGEST,
        "browser_sha256": CHANGED_DIGEST if changed else NORMAL_DIGEST,
        "browser_total": 100 if changed else 90,
        "browser_status": "confirmed",
        "mutation_matches": int(changed),
        "mutation_applications": int(changed),
    }


def good_capture(
    workspace: Path = MUTANT, *, enabled: bool = True, target: str = "/api/summary"
) -> Capture:
    spec = str(workspace / "specs/checkout.spec")
    spec_fields: dict[str, object] = {"id": spec, "filename": spec}
    scenario_fields: dict[str, object] = {
        "id": f"{spec}:3",
        "filename": spec,
        "line": 3,
        "name": EXPECTED.name,
        "parentId": spec,
    }
    return Capture(
        workspace,
        0,
        jsonl(
            {"type": "suiteStart"},
            {"type": "specStart", **spec_fields},
            {"type": "scenarioStart", **scenario_fields},
            {"type": "scenarioEnd", **scenario_fields, "result": {"status": "pass"}},
            {"type": "specEnd", **spec_fields, "result": {"status": "pass"}},
            {"type": "suiteEnd", "result": {"status": "pass"}},
        ),
        jsonl(
            *(
                {
                    "scenario": EXPECTED.name,
                    "step": step,
                    "failed": False,
                    "message": "",
                }
                for step in EXPECTED.steps
            )
        ),
        json_bytes(browser_record(enabled=enabled, target=target)),
        READS,
    )


def failure_capture(
    *, step: str = TOTAL_ASSERTION, source: Path | None = None
) -> Capture:
    source = source or MUTANT / "step_impl/browser_checkout.py"
    capture = good_capture()
    message = "Expected displayed total 90, observed 100"
    error = {
        "text": step,
        "filename": str(Path("specs/checkout.spec")),
        "message": message,
        "stackTrace": f'  File "{source}", line 42, in displayed_total\nAssertionError: {message}\n',
    }
    assert capture.report is not None
    records = [json.loads(line) for line in capture.report.splitlines()]
    records[3]["result"] = {"status": "fail", "errors": [error]}
    for record in records[4:]:
        record["result"]["status"] = "fail"
    hooks = [
        {
            "scenario": EXPECTED.name,
            "step": hook,
            "failed": hook == step,
            "message": message if hook == step else "",
        }
        for hook in EXPECTED.steps
    ]
    return replace(capture, report=jsonl(*records), hooks=jsonl(*hooks), exit_code=1)


def observed(capture: Capture, *, enabled: bool = True, target: str = "/api/summary"):
    return normalize(
        capture,
        EXPECTED,
        target=target,
        enabled=enabled,
        normal_digest=NORMAL_DIGEST,
        changed_digest=CHANGED_DIGEST,
    )


class ObservationTests(unittest.TestCase):
    def test_native_error_may_name_only_the_selected_spec_absolutely(self) -> None:
        original = failure_capture()
        self.assertIsNotNone(original.report)
        records = [json.loads(line) for line in (original.report or b"").splitlines()]
        error = records[3]["result"]["errors"][0]
        error["filename"] = str(MUTANT / "specs/checkout.spec")
        self.assertEqual(
            observed(replace(original, report=jsonl(*records))).attribution,
            Attribution.RELEVANT_ASSERTION,
        )
        error["filename"] = str(MUTANT.parent / "other/specs/checkout.spec")
        self.assertEqual(
            observed(replace(original, report=jsonl(*records))).detail,
            "FAILURE_NOT_CORROBORATED",
        )

    def test_only_the_terminal_assertion_can_attest_the_mutation_site(self) -> None:
        message = "Locator expected not to have text '90'\nActual value: 90 \n"
        header = "Traceback (most recent call last):\n"
        expected = '  File "original/step_impl/playwright_checkout.py", line 6, in exercise_playwright'
        earlier = header + expected + "\nAssertionError: " + message
        self.assertEqual(terminal_assertion_frames(message, earlier), (expected,))
        chained = earlier + "\nDuring handling of the above exception:\n\n" + header
        self.assertEqual(
            terminal_assertion_frames(message, chained + "RuntimeError: " + message), ()
        )
        unexpected = '  File "another.py", line 6, in exercise_playwright'
        self.assertEqual(
            terminal_assertion_frames(
                message, chained + unexpected + "\nAssertionError: " + message
            ),
            (unexpected,),
        )

    def test_complete_native_pass_and_verified_delivery(self) -> None:
        run = observed(good_capture())
        self.assertEqual(
            (run.report, run.outcome, run.activation, run.attribution),
            (
                ReportStatus.COMPLETE,
                RunOutcome.PASS,
                Activation.ACTIVATED,
                Attribution.NONE,
            ),
        )

    def test_route_miss_requires_unchanged_response_and_request_trace(self) -> None:
        target = "/api/unrequested-summary"
        capture = good_capture(target=target)
        self.assertIs(
            observed(capture, target=target).activation, Activation.NOT_ACTIVATED
        )
        self.assertIs(
            observed(replace(capture, requests=()), target=target).activation,
            Activation.UNKNOWN,
        )
        self.assertIs(observed(capture).activation, Activation.UNKNOWN)

    def test_ambiguous_browser_evidence_never_confirms_delivery(self) -> None:
        for key, value in (
            ("mutation_matches", True),
            ("mutation_matches", 2),
            ("mutation_applications", 0),
            ("mutation_enabled", 1),
            ("browser_total", 100.0),
            ("browser_sha256", NORMAL_DIGEST),
            ("upstream_sha256", CHANGED_DIGEST),
        ):
            with self.subTest(field=key, value=value):
                browser = json_bytes({**browser_record(), key: value})
                self.assertIs(
                    observed(replace(good_capture(), browser=browser)).activation,
                    Activation.UNKNOWN,
                )

    def test_missing_native_report_cannot_be_inferred_from_passing_hooks(self) -> None:
        run = observed(replace(good_capture(), report=None))
        self.assertEqual(
            (run.report, run.outcome, run.activation),
            (ReportStatus.MISSING, RunOutcome.NOT_RUN, Activation.ACTIVATED),
        )
        self.assertTrue(run.passing_hook_trace)
        self.assertEqual(run.exit_code, 0)
        self.assertFalse(
            observed(
                replace(good_capture(), report=None, hooks=None)
            ).passing_hook_trace
        )

    def test_native_crash_without_a_report_remains_infrastructure_evidence(
        self,
    ) -> None:
        run = observed(replace(good_capture(), report=None, exit_code=0xC0000005))
        self.assertEqual(
            (run.report, run.outcome), (ReportStatus.MISSING, RunOutcome.INFRA_ERROR)
        )

    def test_invalid_or_oversize_json(self) -> None:
        for invalid in (
            b"\x80",
            b"{",
            b"[]",
            b'{"type":"out","type":"suiteStart"}',
            b'{"type":"out","duration":Infinity}',
            b" " * (CAPTURE_LIMIT + 1),
        ):
            with self.subTest(invalid=invalid[:80]):
                self.assertIs(
                    observed(replace(good_capture(), report=invalid)).report,
                    ReportStatus.MALFORMED,
                )

    def test_report_id_order_and_hook_history_checked(self) -> None:
        base = good_capture()
        assert base.report is not None
        rows = [json.loads(line) for line in base.report.splitlines()]
        for report in (
            jsonl(*rows[:-1]),
            jsonl(*rows[:2], rows[3], rows[2], *rows[4:]),
            jsonl(*rows[:3], {**rows[3], "parentId": "foreign"}, *rows[4:]),
            jsonl(*rows[:3], {**rows[3], "filename": "unrelated.spec"}, *rows[4:]),
            jsonl(*rows[:3], {**rows[3], "id": "stale"}, *rows[4:]),
            jsonl(*rows[:3], {**rows[3], "line": 3.0}, *rows[4:]),
            base.report + base.report,
            jsonl(
                *rows[:4],
                {
                    **rows[4],
                    "result": {"status": "pass", "errors": [{"message": "unexpected"}]},
                },
                rows[5],
            ),
            jsonl(
                *rows[:5],
                {
                    **rows[5],
                    "result": {"status": "pass", "errors": [{"message": "unexpected"}]},
                },
            ),
        ):
            self.assertIs(
                observed(replace(base, report=report)).report, ReportStatus.INCOMPLETE
            )
        self.assertIs(
            observed(replace(base, hooks=None)).report, ReportStatus.INCOMPLETE
        )
        self.assertIs(
            observed(replace(base, exit_code=1)).report, ReportStatus.INCOMPLETE
        )

    def test_attribution_requires_verified_step_source_and_delivery(self) -> None:
        capture = failure_capture()
        actual = observed(capture)
        self.assertEqual(
            (actual.outcome, actual.attribution),
            (RunOutcome.ASSERTION_FAIL, Attribution.RELEVANT_ASSERTION),
        )
        self.assertIs(
            observed(failure_capture(source=MUTANT / "other.py")).attribution,
            Attribution.UNKNOWN,
        )
        self.assertIs(
            observed(replace(capture, browser=None)).attribution, Attribution.UNKNOWN
        )

    def test_forced_runner_timeout_takes_precedence_over_captured_pass(self) -> None:
        run = observed(replace(good_capture(), exit_code=None, process_timed_out=True))
        self.assertEqual(
            (run.report, run.outcome, run.detail),
            (ReportStatus.INCOMPLETE, RunOutcome.TIMEOUT, "RUNNER_TIMEOUT"),
        )

    def test_exact_locator_probe_is_distinct_from_a_browser_launch_timeout(
        self,
    ) -> None:
        captured = failure_capture(step=VISIT)
        assert captured.report is not None
        rows = [json.loads(line) for line in captured.report.splitlines()]
        failure = rows[3]["result"]["errors"][0]
        for message, detail in (
            (
                'Locator.wait_for: Timeout 250ms exceeded.\n  - waiting for locator("#absent-timeout-probe")',
                "CHECKOUT_LOCATOR_TIMEOUT",
            ),
            ("BrowserType.launch: Timeout 15000ms exceeded.", "PLAYWRIGHT_TIMEOUT"),
        ):
            failure.update(
                message=message,
                stackTrace=f"playwright._impl._errors.TimeoutError: {message}",
            )
            hooks = jsonl(
                {
                    "scenario": EXPECTED.name,
                    "step": VISIT,
                    "failed": True,
                    "message": message,
                }
            )
            run = observed(
                replace(captured, report=jsonl(*rows), hooks=hooks, browser=None)
            )
            self.assertEqual((run.outcome, run.detail), (RunOutcome.TIMEOUT, detail))

    def test_controls_require_fresh_complete_comparable_runs(self) -> None:
        a = observed(
            good_capture(MUTANT.parent / "control-a", enabled=False), enabled=False
        )
        b = observed(
            good_capture(MUTANT.parent / "control-b", enabled=False), enabled=False
        )
        self.assertIs(assess_baseline((a, b)), Baseline.PASS)
        self.assertIs(assess_baseline(()), Baseline.NOT_RUN)
        for controls in (
            (a,),
            (a, a),
            (a, replace(b, scenario="different")),
            (a, replace(b, mutation_enabled=True)),
            (a, replace(b, chromium="999.0.0.0")),
            (a, replace(b, report=ReportStatus.MISSING)),
            (a, replace(b, activation=Activation.UNKNOWN)),
        ):
            with self.subTest(controls=controls):
                self.assertIs(assess_baseline(controls), Baseline.FAILED)
        self.assertIs(
            assess_baseline((a, replace(b, outcome=RunOutcome.ASSERTION_FAIL))),
            Baseline.FLAKY,
        )
