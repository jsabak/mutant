# M3 MVP acceptance plan

The public report records the intervention family, evidence, verdict and exclusions. Freeze these checks before adding the report and campaign interfaces.

| Acceptance | Independent expected evidence |
|---|---|
| A-16 | In a sample with two conclusive behavior runs, one of them detected, and two exclusions, behavior counts are 4 planned, 2 conclusive, 2 excluded and detection rate 1/2. Testware gets its own denominator. An empty denominator displays as unavailable. JSON validates against the packaged schema. HTML preserves every result and escapes injected labels. |
| A-17 | A campaign that exhausts a deadline or mutant limit, or is cancelled, retains completed results and shows exactly which IDs remain pending. A gated incomplete run exits 3. A completed run that misses an explicit threshold exits 1. Invalid input exits 2. Report-only completed runs exit 0. |
| A-18 | Install the wheel in a fresh environment outside the source tree. With pinned Gauge and Chromium already provisioned, run a separately authored synthetic consumer on Windows and Linux with no new package installation or external runtime traffic. Validate source archive and wheel contents. |
| A-19 | Register one example operator through the documented local Python interface. It produces a deterministic validated edit in an isolated copy. Duplicate IDs, invalid ranges, unsupported edits and stale sources are refused. |
| A-20 | The same fingerprint and selected mutant ID reproduce the disposition and reason. A change to a declared source or target refuses replay before launching the runner. A second consumer scenario exercises a distinct target. |

Implement reporting first, then the bounded local runtime and clean consumer checks. Keep incomplete evidence visible. Do not copy raw native output or arbitrary network payloads into the public report. Independently measure branch coverage and mutation adequacy against pure-code tests before declaring MVP exit. Publication, final distribution name, license, owner account, visibility and artwork rights remain owner decisions.
