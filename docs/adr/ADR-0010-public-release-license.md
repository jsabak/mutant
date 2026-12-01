# ADR-0010: Public distribution, name and license

- Status: Accepted
- Date: 2026-12-01

## Context

The owner requested a GitHub release for downstream reuse. [ADR-0012](ADR-0012-product-identity.md) records the product identity and artwork provenance.

## Decision

Prepare version `0.1.0` for `jsabak/mutant` under Apache-2.0 with both mascot variants. Use `mutant` for the distribution, Python namespace and CLI. Supply verified wheel and source archives through GitHub Releases after approval of the concrete release.

## Consequences and validation

The user supplied the GitHub repository. The PyPI distribution with the same name is a different project. Give downstream users the GitHub artifact and its checksum. Preserve the third-party and artwork notices and verify security reporting and hosted protections before release.

## Evidence and follow-up

The [owner decision packet](../../evidence/M4-owner-review.md) records the selected release and the conditional publication approval. See the [third-party record](../THIRD_PARTY.md) and [local MVP verification](../../evidence/M3.md).
