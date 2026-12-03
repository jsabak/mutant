# ADR-0015: Discover supported testware mutations offline

- Status: Accepted
- Date: 2026-12-02

## Decision

`plan --discover` takes an opt-in fixture probe and explicit bindings between a Gauge scenario and its instrumented Playwright helper. It uses the existing Gauge parser for scenario steps and the existing Python parser for the two supported text matchers. Reserve each Gauge scenario's first step for setup. Pass generated sites through the declared-site planner and report skips and reasons for ineligible sites.

Use the same runtime evidence and limits as an explicitly declared campaign. A discovered plan lists source locations and marks its mode. `run` and `replay` use that marker to recompute the plan locally and require an exact match before executing. The declared-site plan format stays compatible. No scenario or helper is imported during planning. [Inventory verification](../../evidence/discovery.md)
