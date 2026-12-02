# Experiment semantics and validity contract

## Unit of analysis

One planned intervention, one selected scenario instance, one declared operator version. Use a single mutation by default. Parameterized/data-table scenarios require stable row identity and support proof; unsupported in the narrow PoC. Assign experiment family and scenario identity before executing. Generate IDs from a canonical descriptor including source/fixture/config fingerprints, operator/version, relative location and variant. Never use a line number alone as identity. Do not change fixtures, data, timeouts, browser flags or scenario selection between matched control and mutant runs except the intervention itself.

## Matched control

1. Validate Gauge selection; record exact scenario and row identity, discovered steps and runner identity. Confirm the selected original scenario actually ran (not skipped/not found).
2. Establish a comparable baseline: default two independent fresh successful runs for PoC/MVP claims. Record exact versions, browser mode, context, hooks, route setup, server fixture version and reset policy. A pass after retry is not a clean baseline. The same browser instrumentation (including pass-through routes and any service-worker setting) is present in behavior controls.
3. Nonpassing or inconsistent controls => block the relevant campaign subset (`BASELINE_FAILED` or `FLAKY`). Do not discard failed evidence or cherry-pick.
4. Materialize or register the single intervention, run bounded scenario, collect machine-readable events, reset and clean up. One limited confirmatory rerun of an otherwise ambiguous outcome may be configured; report both. No retry-until-green.

## Behavior mode: incoming observations only

Initial target is a known local fixture JSON GET response. The route intercepts the permitted request, obtains the normal response without changing request method/URL/body, applies an explicit single field replacement to a matched response, and fulfills the route with the changed representation. Validate compatibility of `route.fetch()` / `route.fulfill()` with installed versions; guard against extra redirect hops, implicit retries, pre-existing route conflicts, browser caching changes, service workers, streaming/binary responses and inconsistent content encoding/length. Use a browser context whose network controls are explicit in both baseline and mutant. No wildcard corruption, no arbitrary hosts, no requests mutating server state for fault injection. Default: allowlisted exact origin, read-only GET, one occurrence, bounded body size; unmatched traffic follows declared passthrough policy. Block out-of-policy target and report conflicts. Do not replay POST/PUT/PATCH/DELETE. Never mutate assets on disk or patch application JS.

Record target match, matched occurrence, response content type/status, before/after hashes of canonical payload or bytes (and small synthetic/redacted values when allowed), applied operator, fulfillment success and browser-side evidence that the changed response reached its consumer. A handler call or route match alone does not establish a delivered, observable mutation. If delivery cannot be proven, classify as inconclusive, not survived/killed. Use a fixed synthetic app that displays the response value and a capture of browser-observed data for the PoC. Do not alter the oracle to prove activation. If the UI reconstructs or ignores a field, report this limitation: the mutation was delivered but a business-level effect may not have occurred. Distinguish delivery from propagation to the assertion; label unsupported propagation/attribution rather than claiming universal defect simulation. Future DOM observation changes require an ADR, must remain client-side and must not modify app source/deployment or mask the relevant oracle.

The optional NiceGUI adapter applies the same controls and attribution rules to one incoming Socket.IO label update over WebSocket. The adapter verifies the display before the existing assertion. [NiceGUI guide](NICEGUI.md)

## Classification — dimensions, not one overloaded boolean

| Dimension | Values (proposed stable enum) |
|---|---|
| Baseline | `PASS`, `FAILED`, `FLAKY`, `NOT_RUN` |
| Plan validity | `VALID`, `INVALID`, `UNSUPPORTED` |
| Activation | `ACTIVATED`, `NOT_ACTIVATED`, `UNKNOWN` |
| Run outcome | `PASS`, `ASSERTION_FAIL`, `EXECUTION_FAIL`, `TIMEOUT`, `INFRA_ERROR`, `SKIPPED`, `NOT_RUN` |
| Attribution | `TARGET_ASSERTION`, `RELEVANT_ASSERTION`, `UNRELATED_ASSERTION`, `EXECUTION_ONLY`, `NONE`, `UNKNOWN` |
| Disposition | `DETECTED`, `SURVIVED`, `EXECUTION_BLOCKED`, `NOT_EXERCISED`, `INCONCLUSIVE`, `INVALID`, `UNSUPPORTED`, `BASELINE_FAILED`, `FLAKY`, `EQUIVALENT_REVIEWED` |

Decision rules (ordered; invalid combinations rejected):

- Failed/flaky/unexecuted baseline cannot contribute to a score. Invalid/unsupported intervention is not a survivor. No report, skipped scenario, missing events, timeout, infrastructure error, contradictory evidence or unknown activation => inconclusive (or baseline failure as appropriate).
- A valid plan known not exercised, e.g. code path never reached or HTTP target never matched, is `NOT_EXERCISED`, never `SURVIVED`. Removal activation requires proof the intended scenario/step/path executed with the planned operation omitted, not simply that a file diff exists.
- Valid activated intervention + stable complete PASS => `SURVIVED` with family-specific interpretation. For response mode, require delivery proof; report propagation limitations. For inversion, also distinguish target assertion not reached from an assertion that executed and stayed green.
- Valid activated intervention + attributable expected assertion failure => `DETECTED`. Assertion inversion specifically requires the inverted assertion itself to be reached and to fail; earlier failure is not detection of that assertion. Behavior and action mutations require a relevant oracle relationship supported by evidence or explicit fixture mapping, not just some failure after the mutation.
- Technical failure with a valid activated intervention and clear causal execution break => `EXECUTION_BLOCKED`; unknown technical failure => `INCONCLUSIVE`. A locator timeout or invalid step match is not a business oracle detection. Do not automatically count assertion library exception names as proof of relevance.
- `EQUIVALENT_REVIEWED` requires explicit justified review tied to a declared domain; no automatic equivalence inference from survival. Preserve evidence and report all exclusions. Remove an old equivalence decision if relevant input fingerprints change.

## Metrics and interpretation

For each family/operator show `planned`, `eligible`, `activated`, `detected`, `survived`, `execution_blocked`, `not_exercised`, `invalid`, `unsupported`, `inconclusive`, `baseline_failed`, `flaky`, reviewed equivalents. Counts reconcile to a mutually exclusive disposition; activation is a separate dimension. Define a conditional detection rate = `DETECTED / (DETECTED + SURVIVED)` only for the eligible, activated, conclusively attributed subset; `N/A` for zero denominator. Label it conditional, show denominator and all exclusions, and also report activated/planned and conclusive/planned. No blended cross-family mutation score. Inversion measures falsifiability/execution, not oracle relevance; step deletion survival suggests insensitivity, not proof of redundancy. A changed input can validly yield the same result. Never inflate scores by excluding difficult mutants without showing them.

For user CI gates, allow explicit per-family thresholds and minimum activation/conclusive coverage; an incomplete campaign cannot satisfy a completeness requirement. Thresholds default to report-only until a user opts in; the tool's own acceptance truth table is always strict. Define exit codes in a public contract; propose `0` completed policy pass, `1` policy failure, `2` invalid configuration/environment, `3` incomplete/inconclusive campaign when strict policy requires complete evidence. Revisit exact semantics in ADR before public API stability. A successful command is not synonymous with a high mutation score.

## Cross-experiment (MVP extension)

Freeze an activated behavior mutant B and a test variant T that removes/weakens a specific assertion. Run matched cells: original test/control, original test/B, T/control, T/B. If results are PASS, relevant ASSERTION_FAIL, PASS, PASS, this provides evidence that the removed assertion is necessary for detecting B in the sampled scenario. Each cell has the same reset/config and full attribution; no other failure substituted. Unknown cells => inconclusive. This is a limited causal claim, not proof of redundancy or necessity across all faults. Budget the Cartesian product; opt-in only. Use explicit paired metrics, not general mutant score.
