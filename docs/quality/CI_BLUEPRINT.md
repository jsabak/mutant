# Continuous integration

The [foundation workflow](../../.github/workflows/foundation.yml) builds one universal wheel and source archive and uploads them with `SHA256SUMS` as the `mutant-distribution` artifact. The native consumer jobs download those same files and test them offline with CPython 3.12.4 and 3.13.17 on Windows and Ubuntu 24.04. The optional NiceGUI fixture uses its separate pinned 3.12.4 environment. Fast checks and security checks run with the pinned 3.12.4 development toolchain. The `PR quality gate` job fails when any required upstream job fails or is skipped.

Download `mutant-distribution` from the artifacts of a successful workflow run. The [release checklist](../RELEASE.md) covers publication.

| Job | Trigger | Required checks / details |
|---|---|---|
| fast | PR + push | QG-00/01/02/03: seed checker, formatting, types, unit/contracts, golden operators; clean checkout, pinned dependencies |
| integration | PR + push for implemented scope | QG-04: Gauge/Python runner + Chromium + fixed local app; baseline and attributable mutation assertions; no external endpoints |
| safety | PR + release | QG-05: negative safety tests, dependency/static security/secret scans; no privileged PR secrets |
| self-assurance | PR + push | QG-06: branch coverage and independent mutation testing of core |
| package-matrix | PR + push | QG-07: wheel/sdist and fresh install with a real Gauge example on Linux and Windows |
| review/release | milestone/release | QG-08/09/10: review evidence, license/content checks, approval packet; publication manual/authorized only |

The workflow uses read-only permissions, SHA-pinned actions, explicit timeouts, locked Python installs and deterministic fixtures. Keep raw mutation reports and browser traces private. [Dependabot](../../.github/dependabot.yml) checks Python and GitHub Actions dependencies monthly once its configuration reaches the default branch.
