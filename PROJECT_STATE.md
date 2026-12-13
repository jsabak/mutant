# Project state — living handoff

**Status:** M0 through M4 are complete. Version `0.3.2` is published. The `0.3.3` release candidate adds response omissions, Playwright input replacement, Gauge action swaps, and paired comparisons of text assertion strength. Its optional demo uses NiceGUI 4.2.0 and `meteorjson`. [GitHub releases](https://github.com/jsabak/mutant/releases) · [Changelog](CHANGELOG.md)

**Product name:** MUTANT — MUTANT Uncovers Testware Assumptions Nobody Tested. Primary brand color: `#D17000`. The owner selected `mutant`, Apache-2.0 and the public GitHub repository `jsabak/mutant`. The source release includes both [mascot variants](assets/branding/README.md).

## Current milestone

M4 — published and verified. GitHub protects `main` with pull requests and the required `PR quality gate`. Private vulnerability reporting is enabled, and Dependabot checks for Python and GitHub Actions updates monthly. See the [verification record](evidence/M4-verification.md) and [publication decision](evidence/M4-owner-review.md).

## Accepted constraints

ADR-0001 (scope), ADR-0002 (immutable SUT / incoming browser observations), ADR-0003 (human-cost and evidence policy), ADR-0004 (separate experiment families), ADR-0005 (reproducible isolated execution), ADR-0006 (engine), ADR-0010 (public distribution and license), ADR-0012 (product identity). Proposed decisions remain open in the [ADR registry](docs/adr/README.md).

## Results and evidence

`plan --discover` generates Gauge step removals and Playwright text assertion inversions from the selected spec and instrumented helper bindings. The inventory fixture supplies an independent five-case oracle. [Decision](docs/adr/ADR-0015-testware-discovery.md) · [Verification](evidence/discovery.md)

Behavior discovery expands allowlisted HTTP replacements and NiceGUI label text alternatives. The CLI plans each adapter offline, and the inventory and NiceGUI runners verify the regenerated plan before execution. [Decision](docs/adr/ADR-0016-behavior-discovery.md) · [Verification](evidence/behavior-discovery.md)

The operator fixture exercises typed HTTP values and array swaps, Playwright visibility and count inversions and locator replacement, and indexed Gauge argument selection. A campaign can omit Gauge step removal independently of the configured targets. [Decision](docs/adr/ADR-0018-bounded-mutation-operators.md) · [Example](examples/operators/discovery.toml) · [Verification](evidence/mutation-operators.md)

The booking fixture covers two HTTP removal operators, literal Playwright fill replacement, adjacent Gauge action swapping and a matched exact-text versus substring comparison. [Decision](docs/adr/ADR-0019-response-omissions-and-paired-assertions.md) · [Example](examples/next_operators/discovery.toml) · [Verification](evidence/next-operators.md)

`plan --discover` supports one bounded Gauge spec subtree per campaign. The multi-spec inventory example covers file-qualified Gauge, Playwright and HTTP trials. [Decision](docs/adr/ADR-0017-spec-folder-discovery.md) · [Verification](evidence/spec-folder-discovery.md)

The Gauge parser accepts spec and scenario tags, plain descriptions, and Gauge static argument syntax in discovery, execution and replay. A single-argument declaration can infer its target. A multi-argument declaration supplies an index and expected original. [Consumer guide](docs/CONSUMER.md#discover-testware-mutations) · [Verification](evidence/gauge-static-syntax.md)

### Optional NiceGUI adapter, 2026-12-02

Version `0.2.0` includes one Socket.IO label update through the incoming Playwright boundary. The Gauge fixture verified two controls per scenario, `SURVIVED` for visibility, `DETECTED` for the value assertion, separate miss and transport diagnostics, and replay. The existing HTTP example passed. The adapter attaches to a synchronous consumer context. The general CLI uses its static HTML and HTTP JSON fixture contract. [Decision](docs/adr/ADR-0014-nicegui-label-updates.md) · [Consumer guide](docs/NICEGUI.md) · [Development verification](evidence/nicegui.md)

The Foundation workflow runs the NiceGUI acceptance example from a clean wheel installation on Windows and Ubuntu. Release revisions require that matrix and the existing consumer and assurance checks to pass. [Foundation workflow](https://github.com/jsabak/mutant/actions/workflows/foundation.yml)

[MUTANT v0.2.0](https://github.com/jsabak/mutant/releases/tag/v0.2.0) was published from `78455f6`. All six Foundation jobs passed on that commit, including the native consumer checks on Windows and Ubuntu. [Release verification](https://github.com/jsabak/mutant/actions/runs/46917525716)

The [live checkout](research/classified_checkout.py) has separate [classification](evidence/M1-live.md) and [runner safety](evidence/M1-safety.md) records. The [M2 results](evidence/M2.md) cover the testware operators and cross-root reproduction. The [M3 results](evidence/M3.md) cover offline wheel installation, reproduction, reports, the independent mutation gate and release limits.

The [Gauge download repair](evidence/gauge-download-618.md) was merged through [PR #7](https://github.com/jsabak/mutant/pull/7). The [consumer guide](docs/CONSUMER.md) uses the shared GetGauge lock for matched plugin and package upgrades. [Runner lock decision](docs/adr/ADR-0013-gauge-runner-lock.md)

[PR #9](https://github.com/jsabak/mutant/pull/9) passed hosted checks after authenticating the Gauge Python release metadata request. A later branch update reintroduced a literal GetGauge version. The repair restores the shared lock reference and tests a simulated version bump. See the [incident and verification record](evidence/gauge-metadata-403.md).

The unpublished `0.1.1` release candidate collected the Gauge provisioning and dependency fixes from `2f51bba`. All six hosted checks passed on that base commit. [Candidate verification](https://github.com/jsabak/mutant/actions/runs/46884975453)

## Next-session handoff format

Record date, Git commit/branch, environment, finished acceptance IDs, gate outcomes with evidence links, failed or unavailable checks, open ADRs, one next slice, and a concise owner decision packet only when required. Never record private paths, tokens or customer data in a public commit.
