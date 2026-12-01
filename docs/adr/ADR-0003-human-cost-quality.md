# ADR-0003: Costs of Quality and AI-first evidence

- Status: Accepted
- Date: 2026-11-30

## Context

The owner wants AI to do most work without increasing residual risk or human review load disproportionately.

## Decision

Apply the prevention/appraisal/internal-failure/external-failure cost model in docs/quality/COST_OF_QUALITY.md. Autonomous reversible work; deterministic gates first; independent AI review according to risk; consolidated human escalation only at material blockers and approval boundaries.

## Consequences and validation

Track owner effort and evidence. No unapproved public actions or gate weakening. AI cannot override deterministic failure. Minimize speculative complexity and repetitive human reviews.

## Evidence and follow-up

Seed-level requirement; implementation evidence is pending.
