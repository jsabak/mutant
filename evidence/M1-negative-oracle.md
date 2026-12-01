# M1 negative checkout oracle

Frozen before running the negative trials or implementing the classifier. Scope R2, [A-05 through A-08](../docs/quality/ACCEPTANCE.md), on the same immutable checkout and original response as the [positive oracle](M1-vertical-oracle.md).

Run each case against a fresh copy of the Gauge inputs and a fresh loopback fixture. Correlate Gauge machine events, the independent step hook, browser response digests and actual server request records. Preserve the observed exit code and explicit report availability. Compare the original and copied source bytes after execution.

| Case | Intervention or fault | Required raw observations |
|---|---|---|
| A-05 unmatched route | Arm a plan for exact GET `/api/unrequested-summary` while the page requests `/api/summary`. | Effective scenario passes at 90. The original response is delivered byte for byte. The planned mutation has zero matches and zero applications. Only the two normal requests reach the server. |
| A-06 invalid baseline | Switch on the synthetic precondition fault with mutation disabled. | Gauge exits red at the precondition, browser total is 90, no mutation applies and the total assertion is unreached. With the fault switched off, the guarded scenario passes and reaches the total assertion. |
| A-06 missing baseline selection | Select a scenario absent from the Gauge spec with mutation disabled. | No scenario start or end, no step or browser evidence and no server requests. Native diagnostics identify the missing name even if the exit is zero. |
| A-07 unrelated failure | Activate the real response mutation and independently switch on the same precondition fault. | Browser receives and displays 100. Gauge exits red at the same precondition that failed with the unmodified response. The target total assertion is unreached. |
| A-07 guarded mutation, fault disabled | In a follow-up fixed before execution, activate the mutation and leave the precondition fault off. | Browser displays 100, the precondition passes, and only the targeted total assertion fails. Together with the other guarded trials this separates the precondition fault from the mutation. |
| A-08 missing report | Run the effective control while dropping the Gauge machine-report stream at the capture boundary. | The real process returns zero. The hook records both passing steps and Chromium receives 90. There is no captured scenario report, independently of the remaining artifacts. |
| A-08 missing report after delivery | In a follow-up fixed before its execution, run the weak scenario with the mutation enabled and drop the same report stream. | The process returns zero and both hook records pass. Chromium receives 100, with one recorded application. There is no captured scenario report even with delivery and apparent survival. |
| A-08 timeout | Enable the mutation and wait up to 250 ms inside the browser visit for an element absent from the fixed page. | Both normal requests reach the server. Gauge reports an actual Playwright locator `TimeoutError` on the visit step, the total assertion is unreached, and no completed browser observation file is emitted. Gauge returns within the harness's 20 s subprocess budget. |

These are evidence checks against fixed expectations. The missing-report trial injects loss at the machine-report capture boundary. The timeout trial exercises a browser operation deadline and normal Gauge termination.
