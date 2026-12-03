# ADR-0016: Discover allowlisted behavior mutations

- Status: Accepted
- Date: 2026-12-02

## Decision

`plan --discover` expands the supplied alternatives into one intervention per trial. HTTP uses the existing GET response probe and exact Gauge assertion binding with a bounded integer replacement. The optional `{changed}` token in the configured assertion message becomes the decimal replacement value. NiceGUI uses the existing one-shot label text adapter for the fixed demo and validates each alternative against the demo assertion's supported evidence size.

The offline CLI and the NiceGUI demo launcher share the NiceGUI planner. The launcher owns the application process, runs and replays. Both run paths regenerate the plan and compare exact bytes before starting native execution. Discovery never probes live traffic or adds fields and values itself. [Verification](../../evidence/behavior-discovery.md)
