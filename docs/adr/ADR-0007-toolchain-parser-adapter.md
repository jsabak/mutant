# ADR-0007: Toolchain and parser/adapter strategy

- Status: Proposed
- Date: 2026-11-30

## Context

Gauge and Python have existing parsing and runner capabilities; supported version details require experiments.

## Decision

The [development setup](../../research/README.md) pins CPython 3.12.4, Ruff and mypy for M0. Research used Gauge 1.6.35, its Python plugin and package 0.5.1, and Playwright Python 1.51.0. M1 uses native Gauge events and a step hook. M2 uses single AST-guided byte edits under the restricted Playwright syntax and real Gauge validation. The product Python range and packaging backend remain M3 decisions.

## Consequences and validation

The development lock lists wheel hashes for Windows and Linux x64. Native research runs cover Windows and Ubuntu under WSL2. Product portability still requires clean consumer installation and execution from the package on each declared platform.

The Gauge adapter preserves LF and CRLF byte positions and uses the pinned Gauge scanner's limits. Its static argument lexer mirrors Gauge's delimiters and escape semantics, and supplies the same placeholder boundaries to the runtime binding attestation. Tag lists must finish before an executable step so a deletion cannot change the tags visible to Gauge hooks.

## Evidence and follow-up

[M0 findings and limits](../research/M0_FINDINGS.md).
