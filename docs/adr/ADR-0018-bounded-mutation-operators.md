# ADR-0018: Bounded mutation operators

- Status: Accepted
- Date: 2026-12-05

The operator fixture exercises five mutation families using the existing planner, native runner, and replay path. The configuration supplies HTTP substitutions and array indices, alternative locator IDs, and indexed Gauge arguments. Playwright visibility and count inversions use the existing assertion operator ID. Append indexed argument metadata only when explicitly supplied so existing testware plan identities remain stable.

HTTP mutations apply to one typed field in the exact loopback response. An array swap exchanges elements from the parsed response, preserving their data and member order. Rendered observations must be final values derived from the response in a fixed synthetic fixture. A snapshot of the DOM confirms the observed text, and the runner rejects changed text already visible while the response is held. A shared intermediate status after delivery can still satisfy the snapshot, so the fixture author must exclude shared loading or transition values from the configured observations.

Playwright locator replacements use explicitly declared IDs. Both selectors must identify one element during each control and variant. Gauge indexed replacements verify the expected decoded value before editing the selected source span. The consumer example covers these boundaries through eight trials and replays.

See the [consumer guide](../CONSUMER.md#discover-the-additional-mutation-operators) and the [operator fixture](../../examples/operators/discovery.toml).
