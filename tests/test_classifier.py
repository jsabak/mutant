"""Classifier oracle from the recorded checkout trials and experiment contract."""

import unittest
from dataclasses import asdict, replace
from itertools import product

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

PASS = Evidence(
    plan=PlanValidity.VALID,
    baseline=Baseline.PASS,
    report=ReportStatus.COMPLETE,
    activation=Activation.ACTIVATED,
    outcome=RunOutcome.PASS,
    attribution=Attribution.NONE,
)
TOTAL_FAILURE = replace(
    PASS,
    outcome=RunOutcome.ASSERTION_FAIL,
    attribution=Attribution.RELEVANT_ASSERTION,
)
EARLY_FAILURE = replace(
    PASS,
    outcome=RunOutcome.EXECUTION_FAIL,
    attribution=Attribution.EXECUTION_ONLY,
)
NO_MUTANT_RUN = replace(
    PASS,
    report=ReportStatus.MISSING,
    activation=Activation.UNKNOWN,
    outcome=RunOutcome.NOT_RUN,
)


class RecordedCheckoutTests(unittest.TestCase):
    def test_recorded_positive_trials(self) -> None:
        cases = (
            (
                "effective-mutant",
                TOTAL_FAILURE,
                Decision(Disposition.DETECTED, Reason.ATTRIBUTED_ASSERTION),
            ),
            (
                "weak-mutant",
                PASS,
                Decision(Disposition.SURVIVED, Reason.CONFIRMED_PASS),
            ),
            (
                "guarded-mutant",
                TOTAL_FAILURE,
                Decision(Disposition.DETECTED, Reason.ATTRIBUTED_ASSERTION),
            ),
        )
        for trial, evidence, expected in cases:
            with self.subTest(trial=trial):
                self.assertEqual(classify(evidence), expected)

    def test_recorded_unmatched_route(self) -> None:
        evidence = replace(PASS, activation=Activation.NOT_ACTIVATED)
        self.assertEqual(
            classify(evidence),
            Decision(Disposition.NOT_EXERCISED, Reason.NO_ACTIVATION),
        )

    def test_recorded_ineligible_baselines(self) -> None:
        for trial in ("failed-baseline", "missing-baseline", "missing-report-control"):
            with self.subTest(trial=trial):
                evidence = replace(NO_MUTANT_RUN, baseline=Baseline.FAILED)
                self.assertEqual(
                    classify(evidence),
                    Decision(Disposition.BASELINE_FAILED, Reason.BASELINE_FAILED),
                )

    def test_recorded_unrelated_failure(self) -> None:
        self.assertEqual(
            classify(EARLY_FAILURE),
            Decision(Disposition.INCONCLUSIVE, Reason.UNATTRIBUTED_FAILURE),
        )
        self.assertIs(
            classify(replace(EARLY_FAILURE, baseline=Baseline.FAILED)).disposition,
            Disposition.BASELINE_FAILED,
        )

    def test_recorded_missing_report_after_delivery(self) -> None:
        evidence = replace(PASS, report=ReportStatus.MISSING)
        self.assertEqual(
            classify(evidence),
            Decision(Disposition.INCONCLUSIVE, Reason.REPORT_MISSING),
        )

    def test_recorded_browser_timeout(self) -> None:
        evidence = replace(
            EARLY_FAILURE, outcome=RunOutcome.TIMEOUT, activation=Activation.UNKNOWN
        )
        self.assertEqual(
            classify(evidence),
            Decision(Disposition.INCONCLUSIVE, Reason.RUN_INCOMPLETE),
        )


class ClassificationContractTests(unittest.TestCase):
    def test_plan_and_baseline_prevent_conclusive_verdicts(self) -> None:
        cases = (
            (
                replace(
                    NO_MUTANT_RUN, plan=PlanValidity.INVALID, baseline=Baseline.NOT_RUN
                ),
                Decision(Disposition.INVALID, Reason.PLAN_INVALID),
            ),
            (
                replace(
                    NO_MUTANT_RUN,
                    plan=PlanValidity.UNSUPPORTED,
                    baseline=Baseline.NOT_RUN,
                ),
                Decision(Disposition.UNSUPPORTED, Reason.PLAN_UNSUPPORTED),
            ),
            (
                replace(TOTAL_FAILURE, baseline=Baseline.FLAKY),
                Decision(Disposition.FLAKY, Reason.BASELINE_FLAKY),
            ),
            (
                replace(PASS, baseline=Baseline.NOT_RUN),
                Decision(Disposition.BASELINE_FAILED, Reason.BASELINE_NOT_RUN),
            ),
        )
        for evidence, expected in cases:
            with self.subTest(evidence=evidence):
                self.assertEqual(classify(evidence), expected)

    def test_incomplete_report_can_block_apparent_detection(self) -> None:
        for report, reason in (
            (ReportStatus.MISSING, Reason.REPORT_MISSING),
            (ReportStatus.MALFORMED, Reason.REPORT_MALFORMED),
            (ReportStatus.INCOMPLETE, Reason.REPORT_INCOMPLETE),
        ):
            with self.subTest(report=report):
                self.assertEqual(
                    classify(replace(TOTAL_FAILURE, report=report)),
                    Decision(Disposition.INCONCLUSIVE, reason),
                )

    def test_nonterminal_and_interrupted_runs_are_inconclusive(self) -> None:
        for outcome in (
            RunOutcome.NOT_RUN,
            RunOutcome.SKIPPED,
            RunOutcome.INFRA_ERROR,
            RunOutcome.TIMEOUT,
        ):
            with self.subTest(outcome=outcome):
                evidence = replace(PASS, outcome=outcome)
                self.assertEqual(
                    classify(evidence),
                    Decision(Disposition.INCONCLUSIVE, Reason.RUN_INCOMPLETE),
                )

    def test_unknown_delivery_is_inconclusive(self) -> None:
        for observed in (PASS, TOTAL_FAILURE):
            evidence = replace(observed, activation=Activation.UNKNOWN)
            with self.subTest(evidence=evidence):
                self.assertEqual(
                    classify(evidence),
                    Decision(Disposition.INCONCLUSIVE, Reason.ACTIVATION_UNKNOWN),
                )

    def test_known_route_miss_retains_not_exercised_after_a_complete_failure(
        self,
    ) -> None:
        for observed in (
            TOTAL_FAILURE,
            replace(TOTAL_FAILURE, attribution=Attribution.UNRELATED_ASSERTION),
            EARLY_FAILURE,
        ):
            evidence = replace(observed, activation=Activation.NOT_ACTIVATED)
            with self.subTest(evidence=evidence):
                self.assertEqual(
                    classify(evidence),
                    Decision(Disposition.NOT_EXERCISED, Reason.NO_ACTIVATION),
                )

    def test_plan_baseline_and_incomplete_run_take_precedence_over_a_route_miss(
        self,
    ) -> None:
        miss = replace(PASS, activation=Activation.NOT_ACTIVATED)
        for evidence, expected in (
            (replace(miss, plan=PlanValidity.INVALID), Disposition.INVALID),
            (replace(miss, baseline=Baseline.FLAKY), Disposition.FLAKY),
            (replace(miss, baseline=Baseline.FAILED), Disposition.BASELINE_FAILED),
            (replace(miss, report=ReportStatus.MISSING), Disposition.INCONCLUSIVE),
            (replace(miss, outcome=RunOutcome.TIMEOUT), Disposition.INCONCLUSIVE),
            (
                replace(miss, attribution=Attribution.RELEVANT_ASSERTION),
                Disposition.INCONCLUSIVE,
            ),
        ):
            with self.subTest(evidence=evidence):
                self.assertIs(classify(evidence).disposition, expected)

    def test_assertions_require_target_or_relevant_attribution(self) -> None:
        for attribution in (
            Attribution.UNRELATED_ASSERTION,
            Attribution.UNKNOWN,
            Attribution.NONE,
        ):
            with self.subTest(attribution=attribution):
                self.assertEqual(
                    classify(replace(TOTAL_FAILURE, attribution=attribution)),
                    Decision(Disposition.INCONCLUSIVE, Reason.UNATTRIBUTED_FAILURE),
                )
        self.assertEqual(
            classify(replace(TOTAL_FAILURE, attribution=Attribution.TARGET_ASSERTION)),
            Decision(Disposition.DETECTED, Reason.ATTRIBUTED_ASSERTION),
        )

    def test_caused_technical_break_is_execution_blocked(self) -> None:
        self.assertEqual(
            classify(replace(EARLY_FAILURE, causal_execution_break=True)),
            Decision(Disposition.EXECUTION_BLOCKED, Reason.CAUSAL_EXECUTION_FAILURE),
        )

    def test_contradictions_are_inconclusive(self) -> None:
        for evidence in (
            replace(PASS, attribution=Attribution.TARGET_ASSERTION),
            replace(PASS, attribution=Attribution.UNKNOWN),
            replace(TOTAL_FAILURE, attribution=Attribution.EXECUTION_ONLY),
            replace(EARLY_FAILURE, attribution=Attribution.RELEVANT_ASSERTION),
            replace(PASS, causal_execution_break=True),
            replace(
                EARLY_FAILURE, causal_execution_break=True, attribution=Attribution.NONE
            ),
            replace(
                EARLY_FAILURE,
                activation=Activation.NOT_ACTIVATED,
                causal_execution_break=True,
            ),
        ):
            with self.subTest(evidence=evidence):
                self.assertEqual(
                    classify(evidence),
                    Decision(Disposition.INCONCLUSIVE, Reason.CONTRADICTORY_EVIDENCE),
                )

    def test_reject_raw_values_at_normalized_api(self) -> None:
        for field, raw in (
            ("plan", "VALID"),
            ("baseline", "PASS"),
            ("report", "COMPLETE"),
            ("activation", "ACTIVATED"),
            ("outcome", "PASS"),
            ("attribution", "NONE"),
            ("causal_execution_break", 1),
        ):
            fields = asdict(PASS)
            fields[field] = raw
            with self.subTest(field=field), self.assertRaisesRegex(TypeError, field):
                Evidence(**fields)

    def test_conclusive_verdicts_imply_all_required_evidence(self) -> None:
        for plan, baseline, report, activation, outcome, attribution, causal in product(
            PlanValidity,
            Baseline,
            ReportStatus,
            Activation,
            RunOutcome,
            Attribution,
            (False, True),
        ):
            evidence = Evidence(
                plan=plan,
                baseline=baseline,
                report=report,
                activation=activation,
                outcome=outcome,
                attribution=attribution,
                causal_execution_break=causal,
            )
            result = classify(evidence).disposition
            if result in (
                Disposition.DETECTED,
                Disposition.SURVIVED,
                Disposition.EXECUTION_BLOCKED,
                Disposition.NOT_EXERCISED,
            ):
                self.assertIs(plan, PlanValidity.VALID, evidence)
                self.assertIs(baseline, Baseline.PASS, evidence)
                self.assertIs(report, ReportStatus.COMPLETE, evidence)
                self.assertIs(
                    activation,
                    Activation.NOT_ACTIVATED
                    if result is Disposition.NOT_EXERCISED
                    else Activation.ACTIVATED,
                    evidence,
                )
            if result is Disposition.DETECTED:
                self.assertIs(outcome, RunOutcome.ASSERTION_FAIL, evidence)
                self.assertIn(
                    attribution,
                    (Attribution.TARGET_ASSERTION, Attribution.RELEVANT_ASSERTION),
                    evidence,
                )
            if result is Disposition.SURVIVED:
                self.assertIs(outcome, RunOutcome.PASS, evidence)
                self.assertIs(attribution, Attribution.NONE, evidence)
            if result is Disposition.EXECUTION_BLOCKED:
                self.assertIs(outcome, RunOutcome.EXECUTION_FAIL, evidence)
                self.assertIs(attribution, Attribution.EXECUTION_ONLY, evidence)
                self.assertTrue(causal, evidence)
            if result is Disposition.NOT_EXERCISED:
                self.assertIn(
                    outcome,
                    (
                        RunOutcome.PASS,
                        RunOutcome.ASSERTION_FAIL,
                        RunOutcome.EXECUTION_FAIL,
                    ),
                    evidence,
                )
            if result in (
                Disposition.DETECTED,
                Disposition.SURVIVED,
                Disposition.NOT_EXERCISED,
            ):
                self.assertFalse(causal, evidence)
