# M1 live checkout integration oracle

Scope R2, A-02–A-08 and the existing fixture subset of A-12. Verify the [classifier oracle](M1-classifier-oracle.md) through fresh Gauge and Chromium runs. The test runner must produce a machine event stream for the selected scenario. The step hook and browser record corroborate that stream. Derive observations and verdicts from the actual captures independently of the acceptance table.

| Live case | Required result |
|---|---|
| Effective total assertion, delivered replacement | `DETECTED` |
| Weak status assertion, delivered replacement | `SURVIVED` |
| Guarded total assertion, guard fault off | `DETECTED` |
| Exact route miss, complete passing scenario | `NOT_EXERCISED` |
| Guard failure, nonexistent scenario, or lost report at baseline | `BASELINE_FAILED` with the specific control evidence retained |
| Guard failure under matching faulty controls | `BASELINE_FAILED`; capture the faulty mutant only in the explicit diagnostic trial for comparison |
| Guard failure after delivery, diagnostic with normally passing controls | `INCONCLUSIVE`; preserve that the total assertion was unreached |
| Lost mutant report after delivery | `INCONCLUSIVE` despite passing hooks |
| Real Playwright locator timeout | `INCONCLUSIVE`; preserve the timeout |

Conclusive cases require two fresh matched controls. Match the fixed input bytes, selected scenario, target, runtime and browser observations. Deliberately injected report loss, guard failure and browser timeout are diagnostic acquisitions. They cannot establish a conclusive verdict. Verify malformed or inconsistent capture handling with synthetic contract tests.
