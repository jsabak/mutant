# ADR-0006: Engine choice: extend/reuse before custom

- Status: Accepted
- Date: 2026-11-30

## Context

Existing projects may reduce engineering cost but differ in language, source mutation and attribution model.

## Decision

Use a thin Python orchestrator for experiment identity, workspace lifecycle and evidence correlation. Delegate scenario selection and binding validation to Gauge and HTTP delivery to Playwright Python. The M2 proof uses the standard-library AST for its narrowly defined Python subset. The AST supplies UTF-8 byte spans, a single splice preserves surrounding text, and Python compiles the result before native validation. LibCST remains in the M0 comparison.

Cosmic Ray's Python operator extension does not cover Gauge specs or browser activation, and the engine's command outcome would need to be bypassed for trustworthy attribution. Playwright Mutation Gate and HttpMutator have relevant methodology but JavaScript and Java runtime dependencies respectively. Mutmut fits a later independent self-mutation trial. The M0 comparison identified no upstream engine whose extension or fork costs less than maintaining the small Python coordination layer.

## Consequences and validation

Own the cross-layer evidence and isolation invariants while using the native runtime APIs directly. A narrow Gauge syntax check limits eligibility, and native Gauge remains authoritative for selection and binding. Exact source spans passed the CRLF, UTF-8, comment-preservation and syntax checks for the supported Python mutations without a runtime parsing dependency. Expand the parser only when a consumer case justifies broadening the supported grammar.

## Evidence and follow-up

[Pinned comparison and trial results](../research/M0_FINDINGS.md), [M0 execution evidence](../../evidence/M0.md) and [M2 native proof](../../evidence/M2.md).
