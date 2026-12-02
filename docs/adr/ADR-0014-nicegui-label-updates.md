# ADR-0014: Route incoming NiceGUI label updates

- Status: Accepted
- Date: 2026-12-02

## Context

The initial HTTP JSON operator cannot reach NiceGUI label changes delivered over Socket.IO. The stock example needs the same upstream value and Gauge steps in two controls and a variant. [Frozen fixture oracle](../../evidence/nicegui-oracle.md)

## Decision

Extend the incoming observation boundary in ADR-0002 to one supported NiceGUI packet. Use Playwright's synchronous context WebSocket route at the exact IPv4 loopback endpoint. Connect to the real peer and register only the server-side message callback. Playwright forwards the browser's traffic and socket closures. In the first eligible default-namespace `update` packet after `arm()`, replace the one unambiguous JSON string token for the selected `div` element's `text`. If a packet contains duplicate fields or repeats the expected string token, pass it through and record ambiguity. Later packets pass through after the first eligible update. The caller selects the trigger by placing `arm()` just before it and collects display evidence before the business oracle.

Use the existing bounded native Gauge execution, campaign budget, report schema, stable IDs and classifier in a fixture-specific launcher. Bind its plan to the fixed app, dependency lock, spec and steps. Start the snapshotted app on a port bound by the child and use a fresh Chromium session per observation. Require two complete passing controls with identical upstream frame digests. Score a variant only with frame and screen evidence. A value failure also requires the declared Gauge step and escaping source assertion.

## Consequences

The adapter works with a caller-owned synchronous context and requires three explicit hooks. The full CLI keeps its static HTML and HTTP JSON fixture contract. NiceGUI and its dependencies are installed separately for the example. Keeping WebSocket routing and the fixture launcher narrow avoids changing the current loader and introducing an application runner interface. The protocol is pinned to one observed packet layout. The [consumer guide](../NICEGUI.md) documents the runnable scope and unsupported cases.
