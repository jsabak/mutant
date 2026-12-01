# Project state — living handoff

**Status:** M0 through M3 are complete locally as of 2026-11-30. Windows and Ubuntu WSL2 verified the five initial operators, and the installed MVP reproduced all seven inventory verdicts plus a native extension.

**Product name:** MUTANT — MUTANT Uncovers Testware Assumptions Nobody Tested. Primary brand color: `#D17000`. The owner selected `mutant` 0.1.0, Apache-2.0 and the public GitHub repository `jsabak/mutant`. The source release includes both [mascot variants](assets/branding/README.md).

## Current milestone

M4 — local release candidate verified and publication approved subject to passing the hosted checks. The release includes native CI and monthly Dependabot configuration. See the [verification record](evidence/M4-verification.md) and [publication decision](evidence/M4-owner-review.md).

## Accepted constraints

ADR-0001 (scope), ADR-0002 (immutable SUT / incoming browser observations), ADR-0003 (human-cost and evidence policy), ADR-0004 (separate experiment families), ADR-0005 (reproducible isolated execution), ADR-0006 (engine), ADR-0010 (public distribution and license), ADR-0012 (product identity). Proposed decisions remain open in the [ADR registry](docs/adr/README.md).

## Results and evidence

The [live checkout](research/classified_checkout.py) has separate [classification](evidence/M1-live.md) and [runner safety](evidence/M1-safety.md) records. The [M2 results](evidence/M2.md) cover the testware operators and cross-root reproduction. The [M3 results](evidence/M3.md) cover offline wheel installation, reproduction, reports, the independent mutation gate and release limits.

## Open decisions

- Verify the hosted PR quality gate and make it mandatory on `main`.
- Publish the verified `v0.1.0` release assets after the hosted checks pass.

## Next-session handoff format

Record date, Git commit/branch, environment, finished acceptance IDs, gate outcomes with evidence links, failed or unavailable checks, open ADRs, one next slice, and a concise owner decision packet only when required. Never record private paths, tokens or customer data in a public commit.
