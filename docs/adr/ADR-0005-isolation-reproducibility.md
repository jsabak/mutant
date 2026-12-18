# ADR-0005: Isolation, reproducibility and trustworthy execution

- Status: Accepted
- Date: 2026-11-30

## Context

Mutating consumer testware must not damage original tests or manufacture misleading evidence.

## Decision

Execute testware mutations in disposable workspaces. One intervention per experiment, stable IDs, matched baselines, original source integrity, local synthetic fixture and bounded cleanup. Classify actual observed results deterministically; no LLM runtime.

## Consequences and validation

Workspace layout, reset and event mechanism must be validated experimentally. Do not assert zero-touch integration or security sandbox properties. Record missing evidence explicitly.

The general native campaign fingerprints the exact CPython version. Its universal wheel runs on supported 3.12 and 3.13 interpreters, and replay checks the plan against the current interpreter. The [CI matrix](../quality/CI_BLUEPRINT.md) runs the same built artifact with both Python versions.

## Evidence and follow-up

Seed-level requirement; implementation evidence is pending.
