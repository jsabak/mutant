"""Drive the budget and exit contract from a deterministic clock."""

import unittest
from dataclasses import replace

from test_report import DETECTED, PASS, UNSUPPORTED

from mutant.campaign import (
    Exit,
    Limits,
    RunnerUnavailable,
    Thresholds,
    exit_for,
    run_campaign,
)
from mutant.classifier import Evidence
from mutant.report import Entry, Family, Report, Stop

FINGERPRINT = "5" * 64
PLANNED = tuple(
    Entry(f"{i:064x}", Family.BEHAVIOR, "fixture.edit", "Fixture scenario", None)
    for i in range(3)
)


class CampaignTests(unittest.TestCase):
    def test_bounds_and_empty_plan_are_checked_before_execution(self) -> None:
        for invalid in (
            {"seconds": 0},
            {"seconds": 3601},
            {"seconds": float("inf")},
            {"max_mutants": 0},
            {"max_mutants": 1001},
            {"experiment_seconds": 301},
            {"experiment_seconds": -1},
            {"seconds": True},
        ):
            with (
                self.subTest(invalid=invalid),
                self.assertRaisesRegex(ValueError, "Invalid campaign limits"),
            ):
                Limits(**invalid)
        self.assertEqual(
            Limits(seconds=3600, max_mutants=1000, experiment_seconds=300).max_mutants,
            1000,
        )
        empty = run_campaign(
            FINGERPRINT,
            (),
            lambda row, end: self.fail("Unexpected work"),
            limits=Limits(),
        )
        self.assertEqual(empty, Report(FINGERPRINT, ()))
        with self.assertRaisesRegex(ValueError, "already has executed"):
            run_campaign(
                FINGERPRINT,
                (replace(PLANNED[0], evidence=PASS),),
                lambda row, end: self.fail("Unexpected work"),
                limits=Limits(),
            )
        ticks = iter((0.0, 1.0))
        plan = run_campaign(
            FINGERPRINT,
            PLANNED,
            lambda row, end: self.fail("Expired work"),
            limits=Limits(seconds=1),
            clock=lambda: next(ticks),
        )
        self.assertEqual(plan.stop, Stop.TIME)

    def test_late_experiment_does_not_get_a_conclusive_verdict(self) -> None:
        times = iter((0.0, 0.0, 2.0))
        result = run_campaign(
            FINGERPRINT,
            PLANNED[:1],
            lambda entry, end: PASS,
            limits=Limits(seconds=10, experiment_seconds=1),
            clock=lambda: next(times),
        )
        self.assertEqual(
            result.data()["entries"][0]["verdict"]["disposition"], "INCONCLUSIVE"
        )

    def test_preflight_runner_timeout_retains_pending_plan(self) -> None:
        def preflight(deadline: float) -> None:
            self.assertGreater(deadline, 0)
            raise RunnerUnavailable("Synthetic preflight timeout")

        result = run_campaign(
            FINGERPRINT,
            PLANNED,
            lambda entry, end: self.fail("Runner was invoked"),
            limits=Limits(),
            prepare=preflight,
        )
        self.assertEqual(result.stop, Stop.RUNNER)
        self.assertEqual(result.entries, PLANNED)
        self.assertEqual(exit_for(result, {}), 3)

    def test_limit_has_one_completed_result_and_preserves_pending_ids(self) -> None:
        report = run_campaign(
            FINGERPRINT,
            PLANNED,
            lambda entry, end: DETECTED,
            limits=Limits(max_mutants=1),
        )
        self.assertEqual(report.stop, Stop.LIMIT)
        self.assertEqual(
            [entry.evidence for entry in report.entries], [DETECTED, None, None]
        )
        self.assertEqual(
            tuple(entry.id for entry in report.entries),
            tuple(entry.id for entry in PLANNED),
        )
        self.assertEqual(
            exit_for(report, {Family.BEHAVIOR: Thresholds(0.1)}), Exit.INCOMPLETE
        )

    def test_campaign_deadline_caps_the_per_experiment_deadline(self) -> None:
        now = 100.0
        deadlines: list[float] = []

        def execute(entry: Entry, deadline: float) -> Evidence:
            nonlocal now
            deadlines.append(deadline)
            now += 3
            return PASS

        report = run_campaign(
            FINGERPRINT,
            PLANNED,
            execute,
            limits=Limits(seconds=5, experiment_seconds=4),
            clock=lambda: now,
        )
        self.assertEqual(deadlines, [104.0, 105.0])
        self.assertEqual(report.stop, Stop.TIME)
        self.assertEqual(
            [entry.evidence for entry in report.entries], [PASS, None, None]
        )

    def test_cancelled_and_unavailable_work_preserve_completed_experiments(
        self,
    ) -> None:
        for error, stop in (
            (KeyboardInterrupt(), Stop.CANCEL),
            (RunnerUnavailable(), Stop.RUNNER),
        ):

            def execute(entry: Entry, deadline: float) -> Evidence:
                if entry.id == PLANNED[1].id:
                    raise error
                return PASS

            with self.subTest(stop=stop):
                report = run_campaign(FINGERPRINT, PLANNED, execute, limits=Limits())
                self.assertEqual(report.stop, stop)
                self.assertEqual(
                    [entry.evidence for entry in report.entries], [PASS, None, None]
                )

    def test_opt_in_policy_uses_conditional_rate_and_coverage(self) -> None:
        report = Report(
            FINGERPRINT,
            tuple(
                replace(entry, evidence=evidence)
                for entry, evidence in zip(
                    PLANNED, (PASS, DETECTED, UNSUPPORTED), strict=True
                )
            ),
        )
        self.assertEqual(exit_for(report, {}), Exit.PASS)
        self.assertEqual(
            exit_for(report, {Family.BEHAVIOR: Thresholds(0.5, 0.6, 0.6)}), Exit.PASS
        )
        self.assertEqual(
            exit_for(report, {Family.BEHAVIOR: Thresholds(conclusive_coverage=0.7)}),
            Exit.POLICY_FAILED,
        )
        self.assertEqual(
            exit_for(report, {Family.SPEC: Thresholds(detection_rate=0)}),
            Exit.POLICY_FAILED,
        )
        for value in (float("nan"), -1, 1.1, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                Thresholds(detection_rate=value)
        with self.assertRaises(ValueError):
            Limits(max_mutants=True)
