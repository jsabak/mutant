# Changelog

## 0.1.1

- Use one hash-locked GetGauge version for the Python package, the matching Gauge plugin, and the installed runtime's version checks.
- Authenticate GitHub release metadata requests in CI and retry expired signed Gauge download redirects. Verify the downloaded archives before staging them for offline installation.
- Update the pinned Gauge and CI dependencies, including the transitive requirements for mypy and pip-audit.

## 0.1.0

- Plan, run and replay isolated mutation campaigns for Gauge and synchronous Playwright Python.
- Exercise five operators across Gauge specs, Playwright test code and browser-visible JSON responses.
- Record per-family verdicts and native evidence in JSON and HTML. Support campaign budgets and optional thresholds for CI.
- Provide an inventory example and a custom Gauge argument operator. See the [consumer guide](docs/CONSUMER.md).
- Support the pinned Windows x64 and Linux x64 toolchain with trusted synthetic loopback fixtures.
- Distribute under Apache-2.0 with both orange mascot variants in the source.
