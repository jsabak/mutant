# ADR-0009: Workspace and Gauge integration design

- Status: Proposed
- Date: 2026-11-30

## Context

Consumers have different project layouts, browser factories and reporting plugins.

## Decision

Start with serial execution, isolated copies of explicitly allowed testware, Gauge scenario selection, structured runner/hook evidence, opt-in browser context hook and pass-through baseline. Evaluate available reporting and hook APIs.

## Consequences and validation

Prove no original modifications, no symlink escape, robust cancellation and supported Windows/Linux behavior. No global monkey-patching. Add parallel workers only after state reset and reproducibility tests.

## Evidence and follow-up

Pending research/implementation evidence. Record alternatives, measured results, risks and final decision before accepting this ADR.
