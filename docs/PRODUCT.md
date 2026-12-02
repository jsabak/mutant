# MUTANT — product charter and requirements

MUTANT Uncovers Testware Assumptions Nobody Tested. See [product identity](adr/ADR-0012-product-identity.md).

## Problem and intended user

System and acceptance test suites often go green even with ineffective assertions, omitted business actions or incorrect browser-visible data. The product gives test automation engineers empirical evidence of what a suite can detect, independently of access to the application source. It must be reusable in existing Python/Gauge/Playwright projects and installable without Codex, an LLM or a proprietary service.

## Scope

Three **separate** experiment families:

| Family | Intervention | What stays fixed | Interpretation |
|---|---|---|---|
| `spec` | Gauge `.spec` scenario steps/parameters | Original implementation and SUT | Sensitivity to changed scenario intent |
| `test_code` | Python step definitions, page objects, Playwright actions/assertions | SUT and unaffected testware | Testware execution and oracle sensitivity |
| `behavior` | Incoming responses/observations at the Playwright/browser boundary | Original business steps/oracles; application source and server behavior | Detection of selected simulated black-box faults |

PoC: a single local Gauge scenario, Chromium, Python sync API, Gauge step deletion/parameter replacement, Playwright action deletion/assertion inversion, one typed HTTP JSON response field mutation, structured evidence. Restrict supported syntax; unsupported is explicit. No fake claims of arbitrary Gauge or Playwright compatibility.

MVP: robust bounded support for selected syntax, deterministic discovery/plan/replay, isolation, attribution, JSON + HTML reports, documented install and opt-in integration, CLI and CI-friendly results, reusable operator registration. Add a second fixture scenario and cross-experiments only after core reliability. Parallel local execution and Allure are conditional enhancements, not reasons to delay the usable MVP. DOM-level interception is a proposed later extension, not a required MVP gate. Gauge concepts (`.cpt`), complex tables, async Playwright, multiple browser engines, multi-framework adapters and arbitrary dataflow inference are deferred unless evidence warrants a narrowly scoped addition.

## Application boundary — non-negotiable

The SUT is a fixed artifact. Network behavior mutations alter the response delivered **to the browser** through Playwright routing; never edit source code, deployed artifacts, server-side implementation, outgoing request parameters, or database records to manufacture a fault. A fixed synthetic demo server is allowed to be authored to exercise the tool, but it is never modified between experiments. Normal test actions may create/delete synthetic data when authorized and resettable; the tool itself must not use server mutations as a fault injection mechanism. Initial behavior operators are limited to allowlisted local test-origin, read-only JSON GET responses. See [experiment contract](EXPERIMENTS.md).

## Functional requirements

The optional NiceGUI slice extends the incoming boundary to one local Socket.IO label update. [ADR-0014](adr/ADR-0014-nicegui-label-updates.md)

| ID | Requirement |
|---|---|
| FR-01 | Discover supported Gauge/Python sites; list unsupported sites and reasons, not silent omissions. |
| FR-02 | Plan one intervention per run; stable IDs tied to source/config/operator versions; dry-run without touching SUT or executing tests. |
| FR-03 | Establish comparable stable baselines for the selected scenario and experiment configuration before scoring. |
| FR-04 | Materialize testware variants in isolated workspaces; original tree remains byte-identical; safe cleanup on exceptions/cancellation. |
| FR-05 | Execute only selected Gauge scenarios with verified runner events and timeouts; map generated lines to original sites. |
| FR-06 | Modify a selected incoming response only in a local browser context; prove match, application, delivery and changed bytes; no outbound mutation. |
| FR-07 | Classify activation, execution and attribution separately; no false kills for unrelated failures or missing reports. |
| FR-08 | Produce versioned JSON evidence and human-readable HTML, with per-family metrics and uncertainty; replay a mutant from the same manifest. |
| FR-09 | Supply installable Python package, documented CLI and explicit Gauge/Playwright integration with minimal changes. |
| FR-10 | Support a bounded campaign (budget, timeouts, cancellation, max mutants, dry-run, no uncontrolled external target). |
| FR-11 | Permit new operators through a small, tested extension contract without leaking internal framework details. |
| FR-12 | Provide regression examples of known effective/weak tests, verified against an independent fixture truth table. |

## Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-01 | Reproducible input fingerprint, stable mutant ID and deterministic plan ordering. Same pinned inputs produce the same semantic plan; timestamps and paths are excluded from semantic comparison. |
| NFR-02 | Safe path containment, no shell command interpolation, no unsafe parsing, no unbounded subprocesses, no secrets in default evidence. |
| NFR-03 | No modification of original tests, original app, deployed environment or client repository by a campaign. |
| NFR-04 | Portable Linux and Windows operation for declared supported versions; browser/runner compatibility demonstrated rather than assumed. |
| NFR-05 | Core package runs without AI, remote services, or external network after dependencies and browser are installed. |
| NFR-06 | Clear errors, nonzero exit for incomplete/failed gates, documented meaning of all statuses, no misleading single blended score. |
| NFR-07 | Minimal consumer integration; no changes to business assertions/steps for behavior-mode instrumentation. |
| NFR-08 | Publicly redistributable, auditable dependencies, accessible documentation, explicit license and releases; no client IP or logs. |

## Non-goals

No conventional SUT source-code mutation, test generation by AI, production fault injection, penetration testing, performance testing platform, general test runner, coverage claim beyond executed evidence, or automated test correctness certification. No Robot Framework, Cucumber, Selenium or TypeScript implementation in PoC/MVP.

## Success indicators

A clean external consumer project installs the built wheel, runs a documented Gauge + Playwright campaign on a synthetic fixture, identifies known weak and effective oracles, reproduces the same semantic results, and leaves original files and application unchanged. The report tells the user exactly what was tried, what activated, what failed and why. Use measured benchmark and attention metrics; do not promise a universal mutation score or guaranteed defect detection.
