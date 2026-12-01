# ADR-0004: Separate experiment families and interpretations

- Status: Accepted
- Date: 2026-11-30

## Context

Testware mutations and incoming behavior mutations answer different questions; inversion alone cannot prove business relevance.

## Decision

Maintain spec, test_code and behavior families, separate rates and dispositions, separate activation and attribution evidence. Do not compute a blended mutation score or equate technical failure with relevant oracle detection.

## Consequences and validation

Use matched cross-experiments only with a defined fault and oracle, and make unsupported cases visible. This is a conservative methodological constraint; schema/implementation remains subject to proposed ADR-0008.

## Evidence and follow-up

Seed-level requirement; implementation evidence is pending.
