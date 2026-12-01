# Acceptance catalogue — independent oracle before implementation

These IDs are mandatory for the stated milestone. Tests are not yet implemented; Codex must map each ID to executable test(s) or gate evidence and record exact outcomes. Do not equate this specification with observed results. Fixture truth is fixed before classifier development and checked from raw events; the acceptance oracle must not call the same classifier under test to obtain expected verdicts.

| ID | Stage | Given / when / then (observable acceptance) |
|---|---|---|
| A-00 | M0 | Seed links/registry/check pass; Git status and environment versions recorded; reproducible command documented. |
| A-01 | M0 | Candidate engines inspected and tiny trials executed or specifically blocked; comparison and ADR choose the least-cost compatible path without unsupported claims. |
| A-02 | M1 | Selected Gauge scenario executes in two fresh controls with known effective oracle; machine-readable evidence confirms selected identity, required steps and PASS. |
| A-03 | M1 | Inbound normal JSON `total=90`, mutate only browser-bound value to `100`; original server response stays 90 and app files unchanged; delivered value and relevant assertion failure prove DETECTED. |
| A-04 | M1 | Same activated response mutation, weak scenario checks only fixed success label; full scenario passes, delivery proven; SURVIVED (not certification that app fault truly exists). |
| A-05 | M1 | Allowlisted response selector not matched; scenario passes; NOT_EXERCISED, not survived. Unknown delivery after match is INCONCLUSIVE. |
| A-06 | M1 | Baseline fails, flakes, selects zero scenarios, or skips; relevant campaign not scored; exact failure reason visible. |
| A-07 | M1 | Mutant run fails before targeted assertion or by unrelated assertion/locator; no DETECTED; classify execution-blocked or inconclusive using attribution evidence. |
| A-08 | M1 | Missing/malformed report, timeout or browser/process crash => no detected or survived verdict; bounded termination and evidence retained safely. |
| A-09 | M2 | Gauge step deletion and configured quoted argument replacement generate minimal valid variants; original bytes unchanged; scenario identity remapped correctly; supported and unsupported cases verified by Gauge. |
| A-10 | M2 | Invert a supported Python Playwright assertion; exactly targeted reached assertion fails => DETECTED; not reached or unrelated fail is never target detection; unsupported matchers labeled. |
| A-11 | M2 | Delete a supported standalone Playwright action; expected assertion sensitivity/insensitivity observed; syntactically invalid and ambiguous receivers rejected; technical failure not scored as oracle detection. |
| A-12 | M1 | Boundary adapter never mutates outbound URL/method/body, server code/artifacts or state to manufacture faults; disallowed target/method rejected; control routing parity; verify original response and app hash. |
| A-13 | M1 | Unsafe input path, symlink escape, external origin, malformed/oversize JSON, header/encoding issues and secrets are rejected/redacted safely; no arbitrary execution. |
| A-14 | M2 | Same source, config and tool versions from two independent roots yield same ordered plans/IDs and semantic verdicts; stale plan rejected. |
| A-15 | M2 | Originals hash-identical after pass, fail, exception and cancellation; no leftover browser/runner processes attributable to campaign; no escape outside workspace. |
| A-16 | M3 | JSON schema validated; all dispositions reconcile; rates and denominator independently checked including zero denominator/excluded cases; HTML escaped and matches JSON. |
| A-17 | M3 | Budget/timeouts/max mutants and cancellation respected; incomplete runs visibly incomplete; CI opt-in thresholds/coverage and exit contract tested. |
| A-18 | M3 | Build artifacts install in clean environment outside repo; external synthetic Gauge project follows docs and produces valid campaign; no AI/network after setup. Linux and Windows verified for declared support. |
| A-19 | M3 | A small independently implemented example operator registers through documented extension API; invalid operator contract rejected; no original changes. |
| A-20 | M3 | Replay from plan fingerprint and mutant ID reproduces semantic result; second scenario with different target shows applicability; limitations/unsupported syntax and consumer integration documented. |
| A-21 | M4 | Verified release candidate has license/third-party notices, safe content, dependency/provenance checks, install instructions and explicit owner approval for actual publication. |
| A-X1 | Optional | Matched four-cell cross-experiment demonstrates sampled assertion necessity, or reports inconclusive without overclaim. |
| A-X2 | Optional | Parallel campaigns prove isolated state and same semantic results as sequential; unsupported concurrency fails safely. |

## Independent fixture truth table (minimum)

A fixed local checkout fixture returns synthetic JSON with fields `subtotal: 100`, `discount: 10`, `total: 90`, `status: "confirmed"`. A normal UI displays total and status. No actual payments, accounts or personal data. Plan behavior mutant: exact `GET /api/summary` JSON pointer `/total`, expected 90, replacement 100; verify the UI renders the delivered value; the server's own fixture still returns 90. Fixture hashes verified for all runs. Build the fixture once and keep it immutable across experiments. No app source mutation to simulate faults. Use normal/weak scenario variations as testware, not changes to app.

| Case | Intervention / control | Raw expected outcome | Expected disposition |
|---|---|---|---|
| T01 | Effective oracle, two clean baseline runs | PASS, observed 90 | Eligible baseline |
| T02 | Effective oracle + total→100 delivered | Relevant total assertion fails | DETECTED |
| T03 | Weak status-only oracle + total→100 delivered | PASS, observed 100 | SURVIVED |
| T04 | Exact target not matched | PASS, no activation | NOT_EXERCISED |
| T05 | Match but unknown delivery | No proof of consumption | INCONCLUSIVE |
| T06 | Inverted assertion reaches and fails | Target assertion fail | DETECTED (falsifiability only) |
| T07 | Inverted assertion not reached | Earlier unrelated fail | INCONCLUSIVE / EXECUTION_BLOCKED if causality proved |
| T08 | Scenario skipped / missing report / timeout | No conclusive result | INCONCLUSIVE |
| T09 | Baseline unstable | PASS then FAIL | FLAKY, excluded from score |
| T10 | Invalid emitted variant | Gauge validation fails | INVALID |
| T11 | Unsupported syntax / unknown matcher | No valid plan | UNSUPPORTED |
| T12 | Action deleted, scenario path proves omission, PASS | No relevant failure | SURVIVED (action insensitivity) |
| T13 | Action deleted, relevant assertion fails | Causally attributed | DETECTED |
| T14 | Relevant action cannot execute, locator timeout with proven causal break | Technical fail only | EXECUTION_BLOCKED |
| T15 | Stale source fingerprint | Refuse replay before execution | INVALID |
| T16 | Original effective oracle + B; T removes only total oracle | PASS/FAIL/PASS/PASS in four matched cells | Sampled assertion necessity (optional) |

Additional negative/property tests: enum contradictions, malformed JSON, path traversal, Windows drive/UNC paths, symlink/junction behavior, collision/canonical ID tests, invalid config, HTML injection, unexpected redirection, route conflict, no-match, incompatible content type, stale plan, duplicate matching, process kill/cleanup, budget exhaustion. Make classification a pure function. Enumerate valid/invalid combinations and test partition completeness; an independent mutation tool must challenge the implementation, not merely its test count.
