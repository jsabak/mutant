# M1 classifier oracle

Freeze the expected verdicts before implementing the classifier. Scope R2, with [A-02 through A-08](../docs/quality/ACCEPTANCE.md) and the [experiment contract](../docs/EXPERIMENTS.md). Transcribe normalized evidence from the [positive](M1-vertical.md) and [negative](M1-negative.md) checkout records. Check the resulting verdicts separately from the input extraction.

| Checkout evidence | Expected disposition |
|---|---|
| Effective total assertion fails after confirmed browser delivery. | `DETECTED` |
| Status-only scenario passes after confirmed browser delivery. | `SURVIVED` |
| Complete passing scenario with a confirmed route miss. | `NOT_EXERCISED` |
| The control fails at the precondition, with no intervention. | `BASELINE_FAILED` |
| Gauge exits zero and the selected control never starts. | `BASELINE_FAILED` |
| The control has passing hook records but no captured scenario report. | `BASELINE_FAILED` |
| The precondition fails with the normal response and with the delivered mutant. The total assertion is unreached. | `INCONCLUSIVE` with an eligible baseline supplied separately for the attribution check. A failed control independently blocks classification. |
| With the fault disabled, the guarded scenario reaches the total assertion and only that assertion fails after delivery. | `DETECTED` with an eligible matched baseline. |
| The weak mutant shows changed bytes and passing hooks, but its captured report is absent. | `INCONCLUSIVE` |
| The browser visit hits its deadline and produces a Gauge failure before the total assertion. | `INCONCLUSIVE` |

Use synthetic contract rows for cases absent from the recordings, including an independently verified flaky baseline, invalid and unsupported plans, incomplete or malformed mutant reports, missing delivery, unrelated assertions, and positive causal evidence of an execution break. An invalid or unsupported plan, an ineligible baseline, incomplete evidence, or contradictory dimensions must prevent a conclusive mutation verdict. Require a complete timed run and proven activation before attributing a failure or accepting a survivor.

A complete, consistent record with a proven route miss remains `NOT_EXERCISED` when the selected scenario fails. Its observed failure remains part of the evidence. Ineligible baselines, incomplete runs and contradictory evidence take precedence over a recorded miss.

The pure classifier accepts normalized evidence. Baseline `PASS` means a caller established comparable fresh controls. `ACTIVATED` in behavior mode requires proven application and delivery. A complete report means the caller verified identity, completeness and consistency of the selected scenario and required events. A passed process, one route match, a failure message, or a stack location alone cannot establish those facts. The M1 checkout trials keep their observed evidence and their known limitations. The classifier tests condition on baseline eligibility explicitly where needed to exercise a decision.
