"""Spend one campaign budget across the selected experiment executions."""

import math
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields, replace
from enum import IntEnum

from .classifier import Activation, Attribution, Evidence, ReportStatus, RunOutcome
from .report import MAX_PLANNED, Entry, Family, Report, Stop


class Exit(IntEnum):
    PASS = 0
    POLICY_FAILED = 1
    INVALID_INPUT = 2
    INCOMPLETE = 3


class RunnerUnavailable(RuntimeError):
    """Evidence could not be collected because the runner became unavailable."""


@dataclass(frozen=True)
class Limits:
    seconds: float = 300
    max_mutants: int = 20
    experiment_seconds: float = 60

    def __post_init__(self) -> None:
        if (
            type(self.max_mutants) is not int
            or not 1 <= self.max_mutants <= MAX_PLANNED
            or any(
                type(value) not in {int, float} or not 0 < value <= maximum
                for value, maximum in (
                    (self.seconds, 3_600),
                    (self.experiment_seconds, 300),
                )
            )
        ):
            raise ValueError("Invalid campaign limits")


@dataclass(frozen=True)
class Thresholds:
    detection_rate: float | None = None
    activation_coverage: float | None = None
    conclusive_coverage: float | None = None

    def __post_init__(self) -> None:
        for field in fields(self):
            value = getattr(self, field.name)
            if value is not None and (
                type(value) not in {int, float}
                or not math.isfinite(value)
                or not 0 <= value <= 1
            ):
                raise ValueError("Thresholds must be between zero and one")


def exit_for(report: Report, policy: Mapping[Family, Thresholds]) -> Exit:
    if report.stop is not None:
        return Exit.INCOMPLETE
    families = report.data()["families"]
    for family, threshold in policy.items():
        metrics = families.get(family, {})
        for field in fields(threshold):
            lower = getattr(threshold, field.name)
            actual = metrics.get(field.name)
            if lower is not None and (actual is None or actual < lower):
                return Exit.POLICY_FAILED
    return Exit.PASS


def run_campaign(
    fingerprint: str,
    planned: tuple[Entry, ...],
    execute: Callable[[Entry, float], Evidence],
    *,
    limits: Limits,
    prepare: Callable[[float], None] | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> Report:
    """Invoke bounded work with an absolute per-experiment deadline."""
    if any(entry.evidence is not None for entry in planned):
        raise ValueError("Campaign plan already has executed entries")
    if not planned:
        return Report(fingerprint, ())
    # Validate the complete plan before invoking work.
    Report(fingerprint, planned, Stop.RUNNER)
    remaining = list(planned)
    deadline = clock() + limits.seconds
    stop: Stop | None = None
    try:
        if prepare is not None:
            prepare(deadline)
        for i, entry in enumerate(planned):
            now = clock()
            if now >= deadline:
                stop = Stop.TIME
                break
            if i >= limits.max_mutants:
                stop = Stop.LIMIT
                break
            trial_deadline = min(now + limits.experiment_seconds, deadline)
            evidence = execute(entry, trial_deadline)
            finished = clock()
            if finished >= deadline:
                stop = Stop.TIME
                break
            if finished >= trial_deadline:
                evidence = replace(
                    evidence,
                    report=ReportStatus.INCOMPLETE,
                    outcome=RunOutcome.TIMEOUT,
                    activation=Activation.UNKNOWN,
                    attribution=Attribution.EXECUTION_ONLY,
                    causal_execution_break=False,
                )
            remaining[i] = replace(entry, evidence=evidence)
    except KeyboardInterrupt:
        if any(entry.evidence is None for entry in remaining):
            stop = Stop.CANCEL
    except RunnerUnavailable:
        stop = Stop.RUNNER
    return Report(fingerprint, tuple(remaining), stop)
