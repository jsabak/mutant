# ADR-0011: Initial quality thresholds and CI frequencies

- Status: Proposed
- Date: 2026-11-30

## Context

Deterministic gates should catch defects before owner appraisal, without wasting effort on high-maintenance checks.

## Decision

Use the initial gate matrix: core branch coverage at least 90%, classifier at least 95% plus truth cases, independent scoped mutation score at least 80% with no surviving critical classification/security mutant; validate tools and scope during M0, require thresholds by MVP. Fast per-change, integration/security PR, expensive milestone/release checks.

## Consequences and validation

Numerical values are starting engineering defaults, not standards. Do not fabricate applicability or measured baselines. Once adopted, relaxing mandatory gates requires explicit approval; no coverage gaming or automatic waiver. Record evidence and CI commands.

## Evidence and follow-up

Pending research/implementation evidence. Record alternatives, measured results, risks and final decision before accepting this ADR.
