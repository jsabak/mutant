# M1 vertical fixture oracle

Inputs fixed on 2026-11-30 before integrating Gauge with Chromium. Scope R2. The expected values come from the [acceptance catalogue](../docs/quality/ACCEPTANCE.md) and the immutable [checkout fixture](../research/checkout/app/summary.json).

The scenario visits the same page in every run. The effective scenario checks the displayed total of 90. The weak scenario checks the displayed confirmation status. The fixture server must send the same JSON in each trial. The intervention changes only the browser-bound JSON field `/total` from integer 90 to integer 100. The route and step hooks run in every control and intervention. The app files and the original Gauge steps and spec must retain their bytes.

| Trial | Expected Gauge scenario observation | Expected response observation |
|---|---|---|
| Effective control, first fresh run | Visit and total check pass | Server and browser serve total 90 |
| Effective control, second fresh run | Same scenario and steps pass in a fresh runner and browser context | Server and browser serve total 90 |
| Effective intervention | Visit passes. Total check alone fails with observed 100 and expected 90 | Server sends 90, browser receives and displays 100 |
| Weak control | Visit and status check pass | Server and browser serve total 90, status confirmed |
| Weak intervention | Same steps pass | Server sends 90, browser receives 100, status stays confirmed |

Correlate the selected scenario start and end, step hook observations, browser payload evidence and fixture server requests. A nonzero runner exit alone is insufficient to establish the cause. This slice captures raw cases for A-02–A-04 before classifier coding. A-05–A-08, full A-12/A-13, and evidence schema remain follow-up work.
