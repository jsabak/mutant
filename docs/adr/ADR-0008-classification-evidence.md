# ADR-0008: Evidence schema, verdicts and metrics

- Status: Proposed
- Date: 2026-11-30

## Context

Conservative distinction between activation, test result and attribution is required to avoid false mutation kills.

## Decision

Adopt the dimensional contract and preliminary exit codes in docs/EXPERIMENTS.md as a design candidate. Freeze an independent truth table before classifier coding. Choose versioned JSON schema and stable canonical identifiers; enforce contradictions and report denominators.

The M1 behavior implementation uses typed, immutable normalized evidence. The classifier assesses plan validity, baseline eligibility, report completeness, run outcome, consistency, activation and attribution in that order. A proven miss remains `NOT_EXERCISED` for a complete and consistent run with a failed test. Its failure is preserved in the run outcome. A report that is absent, malformed or incomplete blocks both detection and survival, even if a hook and the browser observations are present. `EXECUTION_BLOCKED` requires positive evidence of a causal technical failure. A failed or unexecuted baseline blocks the campaign subset, and its individual observations remain available to reporting.

## Consequences and validation

Confirm event sources, classify all negative cases, choose final schema after PoC. No threshold or metric change merely to improve score. Public API stabilization needs evidence, migration policy and review.

## Evidence and follow-up

The [M1 classifier oracle](../../evidence/M1-classifier-oracle.md) and [verification record](../../evidence/M1-classifier.md) cover the decision core. The [live checkout evidence](../../evidence/M1-live.md) verifies a fixture-specific normalizer. A reusable consumer evidence adapter, stable JSON schema, metrics and exit codes remain provisional.
