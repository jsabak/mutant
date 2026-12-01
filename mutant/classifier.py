"""Classify a PoC experiment from normalized, immutable evidence."""

from dataclasses import dataclass
from enum import StrEnum


class PlanValidity(StrEnum):
    VALID = "VALID"
    INVALID = "INVALID"
    UNSUPPORTED = "UNSUPPORTED"


class Baseline(StrEnum):
    PASS = "PASS"
    FAILED = "FAILED"
    FLAKY = "FLAKY"
    NOT_RUN = "NOT_RUN"


class ReportStatus(StrEnum):
    COMPLETE = "COMPLETE"
    MISSING = "MISSING"
    MALFORMED = "MALFORMED"
    INCOMPLETE = "INCOMPLETE"


class Activation(StrEnum):
    ACTIVATED = "ACTIVATED"
    NOT_ACTIVATED = "NOT_ACTIVATED"
    UNKNOWN = "UNKNOWN"


class RunOutcome(StrEnum):
    PASS = "PASS"
    ASSERTION_FAIL = "ASSERTION_FAIL"
    EXECUTION_FAIL = "EXECUTION_FAIL"
    TIMEOUT = "TIMEOUT"
    INFRA_ERROR = "INFRA_ERROR"
    SKIPPED = "SKIPPED"
    NOT_RUN = "NOT_RUN"


class Attribution(StrEnum):
    TARGET_ASSERTION = "TARGET_ASSERTION"
    RELEVANT_ASSERTION = "RELEVANT_ASSERTION"
    UNRELATED_ASSERTION = "UNRELATED_ASSERTION"
    EXECUTION_ONLY = "EXECUTION_ONLY"
    NONE = "NONE"
    UNKNOWN = "UNKNOWN"


class Disposition(StrEnum):
    DETECTED = "DETECTED"
    SURVIVED = "SURVIVED"
    EXECUTION_BLOCKED = "EXECUTION_BLOCKED"
    NOT_EXERCISED = "NOT_EXERCISED"
    INCONCLUSIVE = "INCONCLUSIVE"
    INVALID = "INVALID"
    UNSUPPORTED = "UNSUPPORTED"
    BASELINE_FAILED = "BASELINE_FAILED"
    FLAKY = "FLAKY"


class Reason(StrEnum):
    PLAN_INVALID = "PLAN_INVALID"
    PLAN_UNSUPPORTED = "PLAN_UNSUPPORTED"
    BASELINE_FAILED = "BASELINE_FAILED"
    BASELINE_FLAKY = "BASELINE_FLAKY"
    BASELINE_NOT_RUN = "BASELINE_NOT_RUN"
    REPORT_MISSING = "REPORT_MISSING"
    REPORT_MALFORMED = "REPORT_MALFORMED"
    REPORT_INCOMPLETE = "REPORT_INCOMPLETE"
    RUN_INCOMPLETE = "RUN_INCOMPLETE"
    CONTRADICTORY_EVIDENCE = "CONTRADICTORY_EVIDENCE"
    ACTIVATION_UNKNOWN = "ACTIVATION_UNKNOWN"
    NO_ACTIVATION = "NO_ACTIVATION"
    CONFIRMED_PASS = "CONFIRMED_PASS"
    ATTRIBUTED_ASSERTION = "ATTRIBUTED_ASSERTION"
    CAUSAL_EXECUTION_FAILURE = "CAUSAL_EXECUTION_FAILURE"
    UNATTRIBUTED_FAILURE = "UNATTRIBUTED_FAILURE"


@dataclass(frozen=True, slots=True, kw_only=True)
class Evidence:
    """Facts supplied after correlating the selected scenario and intervention.

    Baseline PASS requires comparable fresh controls. COMPLETE requires verified
    identity, completion and required events for the selected scenario.
    ACTIVATED requires observed delivery to the selected browser consumer or
    verified use of the changed testware site. NOT_ACTIVATED requires affirmative
    evidence of a miss or non-application. Ambiguous reachability is UNKNOWN.
    Assertion attribution requires a verified failure site and a documented
    relationship to the planned observation. A causal execution break requires
    direct support for the intervention causing a technical failure.
    """

    plan: PlanValidity
    baseline: Baseline
    report: ReportStatus
    activation: Activation
    outcome: RunOutcome
    attribution: Attribution
    causal_execution_break: bool = False

    def __post_init__(self) -> None:
        for field, enum_type in (
            ("plan", PlanValidity),
            ("baseline", Baseline),
            ("report", ReportStatus),
            ("activation", Activation),
            ("outcome", RunOutcome),
            ("attribution", Attribution),
            ("causal_execution_break", bool),
        ):
            if not isinstance(getattr(self, field), enum_type):
                raise TypeError(f"{field} must be {enum_type.__name__}")


@dataclass(frozen=True, slots=True)
class Decision:
    disposition: Disposition
    reason: Reason


_BASELINE_DECISIONS = {
    Baseline.FAILED: Decision(Disposition.BASELINE_FAILED, Reason.BASELINE_FAILED),
    Baseline.FLAKY: Decision(Disposition.FLAKY, Reason.BASELINE_FLAKY),
    Baseline.NOT_RUN: Decision(Disposition.BASELINE_FAILED, Reason.BASELINE_NOT_RUN),
}
_REPORT_REASONS = {
    ReportStatus.MISSING: Reason.REPORT_MISSING,
    ReportStatus.MALFORMED: Reason.REPORT_MALFORMED,
    ReportStatus.INCOMPLETE: Reason.REPORT_INCOMPLETE,
}
_RELEVANT_ASSERTIONS = {Attribution.TARGET_ASSERTION, Attribution.RELEVANT_ASSERTION}
_COMPLETED_ATTRIBUTIONS = {
    RunOutcome.PASS: {Attribution.NONE},
    RunOutcome.ASSERTION_FAIL: {
        *_RELEVANT_ASSERTIONS,
        Attribution.UNRELATED_ASSERTION,
        Attribution.NONE,
        Attribution.UNKNOWN,
    },
    RunOutcome.EXECUTION_FAIL: {
        Attribution.EXECUTION_ONLY,
        Attribution.NONE,
        Attribution.UNKNOWN,
    },
}


def classify(evidence: Evidence) -> Decision:
    """Return one deterministic disposition and its primary reason."""
    if evidence.plan is PlanValidity.INVALID:
        return Decision(Disposition.INVALID, Reason.PLAN_INVALID)
    if evidence.plan is PlanValidity.UNSUPPORTED:
        return Decision(Disposition.UNSUPPORTED, Reason.PLAN_UNSUPPORTED)
    if evidence.baseline is not Baseline.PASS:
        return _BASELINE_DECISIONS[evidence.baseline]
    if evidence.report is not ReportStatus.COMPLETE:
        return Decision(Disposition.INCONCLUSIVE, _REPORT_REASONS[evidence.report])

    allowed_attributions = _COMPLETED_ATTRIBUTIONS.get(evidence.outcome)
    if allowed_attributions is None:
        return Decision(Disposition.INCONCLUSIVE, Reason.RUN_INCOMPLETE)
    if evidence.attribution not in allowed_attributions or (
        evidence.causal_execution_break
        and (
            evidence.outcome is not RunOutcome.EXECUTION_FAIL
            or evidence.attribution is not Attribution.EXECUTION_ONLY
            or evidence.activation is not Activation.ACTIVATED
        )
    ):
        return Decision(Disposition.INCONCLUSIVE, Reason.CONTRADICTORY_EVIDENCE)
    if evidence.activation is Activation.UNKNOWN:
        return Decision(Disposition.INCONCLUSIVE, Reason.ACTIVATION_UNKNOWN)
    if evidence.activation is Activation.NOT_ACTIVATED:
        return Decision(Disposition.NOT_EXERCISED, Reason.NO_ACTIVATION)

    if evidence.outcome is RunOutcome.PASS:
        return Decision(Disposition.SURVIVED, Reason.CONFIRMED_PASS)
    if evidence.attribution in _RELEVANT_ASSERTIONS:
        return Decision(Disposition.DETECTED, Reason.ATTRIBUTED_ASSERTION)
    if evidence.causal_execution_break:
        return Decision(Disposition.EXECUTION_BLOCKED, Reason.CAUSAL_EXECUTION_FAILURE)
    return Decision(Disposition.INCONCLUSIVE, Reason.UNATTRIBUTED_FAILURE)
