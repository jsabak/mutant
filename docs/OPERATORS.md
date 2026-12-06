# Initial operator catalog

All operator IDs are versioned. Discovery emits a finite, deterministically ordered list of supported candidates and reasons for rejected sites. Application validates preconditions; original and changed artifact hashes and minimal diffs are captured. One intervention per run; test-code parser/formatter preserves unrelated text. Each operator needs positive, negative, malformed and golden tests, a real Gauge/Playwright integration case, and explicit semantics of activation and attribution. Unsupported grammar or uncertain binding must be reported, not guessed.

| ID | Stage | Intervention | Preconditions and interpretation |
|---|---|---|---|
| `gauge.step.remove` | PoC | Remove one ordinary scenario action step | Known scenario, not last required structural step, no setup/teardown/control/table/concept ambiguity. Validate variant. PASS is action-insensitivity, not proof of irrelevance. |
| `gauge.arg.replace` | PoC | Replace an explicitly configured quoted argument | Same step binding and arity; type/domain/variant declared; verify real Gauge binding. No arbitrary business-data generation. |
| `python.pw.action.remove` | PoC | Remove a standalone recognized Playwright action statement | Known receiver/binding and safe statement shape; preserve syntactic block validity; no assignments, control flow, ambiguous alias or shared side effect. Record reachability; earlier failures not detection. |
| `python.pw.assert.invert` | PoC | Toggle supported Playwright expect matcher positive/negative | Explicit mapping, known import and sync call shape; no unsupported matchers or arbitrary negation. Prove target reached and failed. |
| `behavior.http.json.replace` | PoC | Replace a typed scalar at JSON pointer in allowed inbound GET response | Exact allowlist + path + occurrence + content type + expected old value; changed response delivered to browser; no request change or server mutation. |
| `gauge.step.duplicate` | MVP candidate | Duplicate an ordinary action | Safe synthetic reset and idempotence/side effects considered. Never run on a real target by default. |
| `gauge.step.swap_adjacent` | Implemented | Swap two explicitly selected adjacent action lines after setup | Preserve source bytes outside the selected pair. Require exact reversed execution order and a later oracle. |
| `python.pw.input.replace` | Implemented | Replace a literal value in a local browser-only `fill` | Use an allowed alternative and a helper with one fill followed by one exact text assertion. |
| `python.business.arg.replace` | MVP candidate | Change configured Python step/PO call argument | Declared target function and value type; no arbitrary call replacement. |
| `behavior.http.json.remove` | Implemented | Remove one explicitly selected top-level response field | Verify the declared original value and the final rendered change. |
| `behavior.http.json.array.remove` | Implemented | Remove one item from an allowed response array | Verify the original array and the zero-based index. Preserve the surviving items and their ordering. |
| `python.pw.assert.weaken` | Implemented | Compare exact and substring assertions with one matched HTTP text fault | Both arms establish their own controls. Report the comparison outside regular operator rates. |
| `python.assert.remove` | MVP extension | Remove one assertion for matched cross-experiment | No claim based on passing test alone; only paired behavioral results support necessity. |

Do not implement every candidate just to increase scope. Choose the smallest additional operator set that passes real acceptance tests. HTTP status mutation, DOM changes, cookies/storage, WebSockets, concept mutation, broad inference, semantic domain packs and async support are deferred. Outbound mutations and SUT code mutations are prohibited in this project scope.
