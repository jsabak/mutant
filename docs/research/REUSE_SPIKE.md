# Research spike — extend before building

Time-box investigation by evidence, not an arbitrary number of dependencies. Use actual repository revisions, official documentation, compatibility and tiny reproducible tests. Do not treat links/README claims as executed trials. Start with the candidates below, and search for other closely related open-source or academic tools. Verify publication date, license, maintenance and scope before reusing anything. Seed review date: 2026-11-30; revision pins and license checks remain to be done.

## Candidate shortlist and verified starting points

| Candidate | Why investigate | Key question / experiment |
|---|---|---|
| [playwright-mutation-gate](https://github.com/VladyslavDmitriiev/playwright-mutation-gate) | Closest functional comparator. README describes assertion inversion and opt-in browser response rewriting, distinguishes unrelated failures; Node/TypeScript tool. | Inspect pinned source/license; run only synthetic demo if compatible and authorized. Can concepts, report/classification rules or algorithms be reimplemented/reused lawfully without introducing a TypeScript runtime? How does string matching differ from typed JSON selectors? No port/fork decision yet. |
| [Cosmic Ray](https://github.com/sixty-north/cosmic-ray) | Python mutation engine; documentation describes parso operator providers, session persistence, arbitrary test command and worker model. | Pin and inspect license, operator API, file mutation semantics; run an isolated Python test-code mutant invoking a real Gauge scenario. Can non-Python plans/behavior activation and structured classification fit without deep fork? Does it modify file in place, and can it be confined to disposable workspace? |
| [LibCST](https://github.com/Instagram/LibCST) / stdlib AST | Narrow reusable structural mutation primitive. | Compare preservation of formatting/encoding/locations, supported Python grammar, semantic receiver recognition and dependency burden; show minimal action/assertion mutations. |
| [mutmut](https://github.com/boxed/mutmut) | Python mutation alternative, useful for testing the tool's own core. | Evaluate current runner constraints, custom operators, OS/version support, mutation scope and attribution. Do not assume Gauge integration. |
| [mizchi/mutator](https://github.com/mizchi/mutator) | Comparator for application-oriented mutation / runner architecture. | Verify actual maturity and license; likely inspiration only because JS/TS and application mutation are out of MVP scope. |
| [Gauge](https://docs.gauge.org/) + [gauge-python](https://github.com/getgauge/gauge-python) | Native execution, selection and hooks, spec validation. | Use actual Gauge CLI scenario selection and validate; evaluate machine-readable reporting and hooks for step/assertion attribution, concepts/table handling. Avoid duplicating entire parser. |
| [Playwright Python](https://playwright.dev/python/docs/network) | Native browser-side interception. | Verify `route.fetch`/`route.fulfill`, response delivery, no outbound mutation, route precedence and service worker limitations on pinned versions. |

Additional searches: black-box mutation testing, test-case mutation, testware mutation, test oracle assessment, assertion mutation, Gauge mutation, mutation of HTTP responses. Investigate academic approaches as methodology, not proof of available code. Identify other candidate projects if found, including license and exact revision. Do not claim novelty or first-of-kind without evidence.

## Required experiments (reuse gate)

| Spike | Experiment | Evidence to collect |
|---|---|---|
| S1 | Run selected Gauge scenario using CLI and structured result; include no scenario and failed step | Command, version, raw redacted event/report, exit, identity, attribution capability |
| S2 | Mutate Python test code in a disposable copy using Cosmic Ray custom operator or narrower parser, invoke Gauge | Revision/license, minimal patch, control and mutated execution, original hashes, unsupported cases, lifecycle limitations |
| S3 | Mutate Gauge `.spec` step/quoted argument, validate and execute variant without original changes | Structure fidelity, actual step binding, selection mapping, no-match/unsupported tests |
| S4 | Fixed local server responds normally; use Playwright route to deliver typed modified inbound JSON to browser | Server normal-response evidence, matched baseline, changed browser observation, source hash, activation, attribution, no request mutation |
| S5 | Compare existing project's behavior mode and classifier with required contract | Source-level findings, permitted reuse/license, missing features, integration changes, failure modes, language mismatch |

Use a common fixed synthetic fixture. Do not test any external service, install globally, or execute untrusted upstream scripts without inspecting them and isolating the environment. If network is blocked, record exact limitations and perform safe available trials; choose a provisional reversible path only, don't mark mandatory research claims verified.

## Decision worksheet

For each candidate record pinned commit/version, license and obligations, release/maintenance signals with date, architecture fit, required changes/LOC estimate range, Python/Gauge compatibility, boundary compliance, isolated execution, attribution/evidence, dependency/transitive risk, testability, Windows/Linux feasibility, public distribution, incremental human maintenance burden, experiment result and link. Score qualitatively (meets / partial / fails / unverified) with reasons. Hard fail if it requires SUT code mutation, violates isolation, incompatible license or unverifiable scoring. A TypeScript-only core is not an allowed MVP dependency unless owner changes scope; using it as research comparator is fine.

Options: extend upstream via plugin; depend on/reuse library components; fork with upstream tracking; implement thin custom orchestrator with existing parsers/runners. Prefer reuse when interfaces preserve invariants and reduce owner review/maintenance. Do not fork merely to get a head start; review upstream maintenance burden. Record selected option in ADR-0006, exact evidence, consequences, rejection reasons, re-evaluation trigger and remaining risks. Choose reversible local path autonomously where safe; escalate a real material tradeoff only.

## Sources for follow-up

- [Cosmic Ray operator documentation](https://cosmic-ray.readthedocs.io/en/latest/how-tos/operators.html)
- [Cosmic Ray session tutorial](https://cosmic-ray.readthedocs.io/en/latest/tutorials/intro/)
- [Cosmic Ray distributed execution](https://cosmic-ray.readthedocs.io/en/latest/tutorials/distributed/)
- [Gauge execution and scenario selection](https://docs.gauge.org/execution)
- [Playwright Python network routing](https://playwright.dev/python/docs/network)
- [Playwright BrowserContext API](https://playwright.dev/python/docs/api/class-browsercontext)
- [Codex agent instructions guidance](https://github.com/openai/codex/blob/main/codex-rs/protocol/src/prompts/base_instructions/default.md)

These sources establish a starting point, not verified compatibility or licenses of installed versions. No third-party code or copyrighted source content is included in this seed. Record fresh sources, pinned revisions and test evidence in the actual spike report.
