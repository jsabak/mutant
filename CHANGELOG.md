# Changelog

## Unreleased

- Build a universal wheel in GitHub Actions and verify it with CPython 3.12 and 3.13 on Windows and Ubuntu.

## 0.4.0

- Discover and invert Playwright checks for field values, enabled and disabled controls, checkboxes, text fragments, attributes, and accessible names.

## 0.3.3

- Discover HTTP response field omission and array item removal, configured Playwright fill changes, and adjacent Gauge action swaps.
- Compare exact and substring Playwright assertions against the same observed HTTP text fault. Replay both arms and report the comparison outside standard family metrics.
- Upgrade the optional NiceGUI fixture to 4.2.0, which uses `meteorjson` for JSON handling.

## 0.3.2

- Discover Playwright visibility and count inversions and explicitly allowed assertion locator replacements. Allow discovery without Gauge step removals.
- Swap two configured HTTP JSON array items or replace a scalar with an allowed string or boolean of the same type. Verify the rendered change before scoring.
- Replace a selected Gauge argument by index while confirming its original value. [Operator example](examples/operators/discovery.toml)

## 0.3.1

- Preserve Gauge specification and scenario tags, including indented continuations, and descriptions when generating variants. Discovery targets executable steps after setup.
- Parse Gauge static arguments with empty values, Unicode, URL text, and escapes. Keep UTF-8 byte positions under LF and CRLF, and report unterminated arguments by line.
- Match Gauge's scanner limits during planning and replacement so native runs execute the same steps the plan selected. [Verification](evidence/gauge-static-syntax.md)

## 0.3.0

- Discover Gauge step removals and Playwright text assertion inversions offline with `plan --discover`.
- Discover HTTP response and NiceGUI label mutations from explicitly allowed fields and replacement values. The NiceGUI demo launcher verifies and executes its discovered plans and replays.
- Discover nested Gauge `.spec` files under a configured `spec_dir` in a single campaign. Each trial identifies its source spec, including when scenario names are shared across files. [Consumer guide](docs/CONSUMER.md#discover-a-folder-of-gauge-specs)

## 0.2.0

- Add an optional NiceGUI label adapter for caller-owned synchronous Playwright contexts, with a synthetic Gauge example, display evidence and replay. [NiceGUI guide](docs/NICEGUI.md)
- Use one hash-locked GetGauge version for the Python package, Gauge plugin and native version checks. Verify downloaded Gauge archives before offline provisioning.

## 0.1.0

- Plan, run and replay isolated mutation campaigns for Gauge and synchronous Playwright Python.
- Exercise five operators across Gauge specs, Playwright test code and browser-visible JSON responses.
- Record per-family verdicts and native evidence in JSON and HTML. Support campaign budgets and optional thresholds for CI.
- Provide an inventory example and a custom Gauge argument operator. See the [consumer guide](docs/CONSUMER.md).
- Support the pinned Windows x64 and Linux x64 toolchain with trusted synthetic loopback fixtures.
- Distribute under Apache-2.0 with both orange mascot variants in the source.
