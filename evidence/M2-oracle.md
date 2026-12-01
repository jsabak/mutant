# M2 testware mutation oracle

Freeze these expectations before implementing the operators. Scope A-09–A-15 and the [operator catalogue](../docs/OPERATORS.md). Use one intervention per run. Keep the synthetic application and its response fixed at 90 and record all original source hashes.

| Operator | Planned intervention | Expected independent evidence |
|---|---|---|
| Gauge step deletion | Remove the optional precondition step from the guarded scenario. | The original selected scenario passes on two fresh controls. The isolated variant validates. Exactly the planned step is absent from the trace, and the total assertion still runs and passes. |
| Gauge argument replacement | Change the guarded total assertion's quoted argument from 90 to 100. | Binding remains valid. The selected variant reaches only the changed assertion failure, with the displayed value still 90. |
| Playwright action deletion | Remove one standalone status-label click from the checkout testware. | The scope is reached at both markers around the removed call. The actual checkout assertions pass. |
| Playwright assertion inversion | Invert one supported sync Playwright assertion of displayed total 90. | The assertion is reached. The changed matcher fails at the planned source line. A failure at an earlier line does not count. |

Reject ambiguous scenarios, unsupported Gauge constructs, stale input digests, unknown receivers/matchers and variants that cannot be parsed. Reproduce plans across independent roots. Verify isolated originals after deliberate failure and cancellation. Preserve source evidence and evaluate testware decisions separately from response mutation.
