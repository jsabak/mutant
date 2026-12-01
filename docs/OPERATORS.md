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
| `gauge.step.swap_adjacent` | MVP candidate | Swap two allowed adjacent action steps | Preserve structure, do not move assertions/setup blindly, explicit applicability. |
| `python.pw.input.replace` | MVP candidate | Replace `fill`/recognized input argument | Explicit variant set, structural matching, correct binding; avoid real credentials or secret mutation. |
| `python.business.arg.replace` | MVP candidate | Change configured Python step/PO call argument | Declared target function and value type; no arbitrary call replacement. |
| `behavior.http.json.remove` | MVP candidate | Remove an explicitly selected response field | Allowed JSON field, delivery and relevance; field absence may cause technical failure, not automatic detection. |
| `python.assert.remove` | MVP extension | Remove one assertion for matched cross-experiment | No claim based on passing test alone; only paired behavioral results support necessity. |

Do not implement every candidate just to increase scope. Choose the smallest additional operator set that passes real acceptance tests. HTTP status mutation, DOM changes, cookies/storage, WebSockets, concept mutation, broad inference, semantic domain packs and async support are deferred. Outbound mutations and SUT code mutations are prohibited in this project scope.
