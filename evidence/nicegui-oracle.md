# NiceGUI adapter acceptance oracle

Frozen on 2026-12-02 before adapter implementation. The fixture starts with a pending availability label. Its ordinary button handler always supplies 7. A fresh browser and fixture session start every run. The two Gauge scenarios differ only in their final business assertion.

| ID | Trial | Screen before assertion | Gauge result | Expected evidence and disposition |
|---|---|---|---|---|
| NG-01 | Two controls per scenario with routing enabled and replacement disabled | Available items: 7 | All four runs pass | One matched update per run and unchanged forwarded message |
| NG-02 | Visibility oracle with 7 → 12 | Available items: 12 | Pass | One replacement and `SURVIVED` |
| NG-03 | Value oracle with the same 7 → 12 | Available items: 12 | Final value assertion fails | Matching Gauge step, terminal source assertion and corroborating observation yield `DETECTED` |
| NG-04 | Healthy connection with a nonexistent target, then connection failure | Normal value when healthy, no delivery on failure | Healthy visibility check passes, failed connection has no business verdict | `NO_MATCH` and `TRANSPORT_ERROR` respectively. A duplicate candidate is separately `AMBIGUOUS_MATCH` and passes through |
| NG-05 | Existing HTTP JSON example | Existing checkout oracle | Existing expected outcomes | HTTP campaign/checkout verdicts unchanged |
| NG-06 | Replay one planned ID | Same as original trial | Same semantic result | Same plan ID and disposition. Stale input plan is rejected |

R2 implementation plan. First observe the fixture's real socket and label update. Use Playwright inbound routing with a bounded mutation scope and DOM observation. Reuse Gauge evidence normalization, campaign budgets, canonical identities, report serialization and classification. Keep the existing HTTP loader contract and run the new fixture via its own example entry point. Cover malformed, ambiguous, unrelated and unconfirmed evidence before making a release claim.
