# ADR-0001: Scope: Python, Gauge and Playwright Python

- Status: Accepted
- Date: 2026-11-30

## Context

The owner explicitly constrained PoC/MVP to Python and Gauge in the context of Playwright testware mutation.

## Decision

Use Python as the implementation language, Gauge for business scenarios and execution, and Playwright Python for browser automation. No Robot Framework, Cucumber, TypeScript implementation or multi-framework generalization in PoC/MVP.

## Consequences and validation

A common experiment descriptor is reasonable; do not build unused adapters. Other frameworks are research comparators only. Revisit only after successful MVP and a separate scope decision.

## Evidence and follow-up

Seed-level requirement; implementation evidence is pending.
