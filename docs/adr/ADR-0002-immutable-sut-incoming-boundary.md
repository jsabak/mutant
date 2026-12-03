# ADR-0002: Immutable SUT and incoming browser-observation boundary

- Status: Accepted
- Date: 2026-11-30

## Context

The owner clarified that behavior mutation happens at the Playwright input boundary, not by mutating application code.

## Decision

Keep the SUT source, binaries, assets, deployment and server-side behavior unchanged. In behavior mode change only responses or observations delivered to the browser through a test-side adapter; initially allowlisted local JSON GET responses. Original business actions and assertions remain intact. Outbound mutations, server mutation and SUT code changes are prohibited.

## Consequences and validation

A matched pass-through baseline and evidence of actual delivery are mandatory. DOM-level observation mutation is deferred and requires a boundary ADR. The synthetic fixture may be authored once but never modified between experiments. Normal test actions remain allowed in a resettable environment. No claim to cover all defects.

## Evidence and follow-up

The optional NiceGUI adapter extends the initial transport scope to a specific incoming label update. [ADR-0014](ADR-0014-nicegui-label-updates.md)
