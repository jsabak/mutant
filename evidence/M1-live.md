# M1 live Gauge and Chromium classification

Date 2026-11-30. Parent commit `a0bf811` on local `master`. Scope R2. [Live acceptance oracle](M1-live-oracle.md). Command `python research/classified_checkout.py` from the pinned research environment. The classifier received typed data from the new [checkout normalizer](../mutant/checkout_evidence.py) on the same invocation that ran Gauge.

| Case | Baseline | Actual candidate observation | Verdict |
|---|---|---|---|
| Effective total | PASS | Delivered 100. Total assertion failed. | DETECTED |
| Weak status | PASS | Delivered 100. Both steps passed. | SURVIVED |
| Guarded total | PASS | Delivered 100. Guard passed. Total assertion failed. | DETECTED |
| Route miss | PASS | Zero matches and applications. Original payload reached Chromium. | NOT_EXERCISED |
| Failing control | FAILED | The guard failed in both controls. Candidate withheld. | BASELINE_FAILED |
| Missing scenario | FAILED | Gauge exit zero, zero scenario events, diagnostic names the missing selection. Candidate withheld. | BASELINE_FAILED |
| Missing control report | FAILED | Both controls exited zero with passing hooks and no machine report. Candidate withheld. | BASELINE_FAILED |
| Unrelated failure with matched faulty controls | FAILED | In the explicit diagnostic replay, delivered 100 and reproduced the guard failure. Total assertion unreached. | BASELINE_FAILED |
| Unrelated failure with deliberate diagnostic fault | PASS | Delivered 100. The guard failed before the total assertion. | INCONCLUSIVE |
| Missing candidate report | PASS | Delivered 100 and exit zero. Passing independent hooks, absent machine report. | INCONCLUSIVE |
| Browser timeout | PASS | Actual 250 ms locator timeout after both expected GETs. No proven complete browser delivery. | INCONCLUSIVE |

Two fresh controls were collected per identical selection, target and acquisition profile and reused within the fixed run. Browser delivery required the planned request trace, exact digests and displayed value. Report completeness required the full selected Gauge suite/spec/scenario lifecycle, agreeing exit code and matching ordered hooks. The copied fixture inputs and original application files matched their starting bytes. Diagnostic perturbations are explicitly marked in the result and cannot emit conclusive verdicts.

## Verification

Windows x64, CPython 3.12.4, Gauge 1.6.35, getgauge 0.5.1, Playwright 1.51.0 and Chromium 134.0.6998.35.

| Gate | Command and outcome | Evidence |
|---|---|---|
| QG-00 | `python scripts/check_seed.py` and Git diff check, exit 0 | `.quality/qg00-m1-live.txt`. |
| QG-01/02 | `python scripts/check_foundation.py`, exit 0 | `.quality/qg01-m1-live.txt`. Six seed tests and 27 contract tests, including malformed, oversized, mismatched and truncated captures. |
| QG-04 fixed checkout | `python research/classified_checkout.py`, exit 0 | 21:51:07–21:51:47 Europe/Warsaw. 22 Gauge invocations, 11 verified verdicts. `.quality/m1-live-final.txt`; `.quality/classified-checkout-qmmssu_q/verdicts.jsonl`, SHA-256 `242a33d4ec4dca9422eeef90536dd853fa8a0f218385697b38bb219e2e3d8a38`. Raw and normalized per-run files are adjacent. |
| QG-08 focused review | Independent review and recheck | Added rejection of contradictory outer Gauge errors, conclusive diagnostic results, and lookalike timeout provenance. Copied only the three known Gauge fixture files. |

The earlier run is retained as `.quality/m1-live-first.txt`. The current slice covers A-02–A-08 for the exercised fixture paths. Whole-process timeout and cleanup, full A-12/A-13 safety coverage, and a public evidence schema remain open.
