# Booking operator verification

The booking fixture defines the expected outcomes independently of the classifier. Its HTML and response remain fixed across the campaign. One disposable copy is used per Gauge run.

| Acceptance | Native expectation observed on Windows and Linux |
|---|---|
| NX-01 | Delivery date omission rendered the fallback. The date assertion detected the omission and the heading check survived it. |
| NX-02 | The selected slot was removed. The exact count detected the removal and the nonempty check survived it. |
| NX-03 | The alternative input selected a different chair. The exact result assertion detected the input change. |
| NX-04 | Reversing the currency and preview actions left the earlier currency in the preview. The later Gauge assertion detected the change. |
| NX-05 | Both matcher controls passed. The two faults received identical response bytes. The exact matcher detected the change and substring matching survived, giving `DETECTION_LOST`. The two arms did not increase the behavior denominator. |
| NX-06 | The installed CLI builds a plan, runs Gauge and Chromium, and records the native results. Independent comparison against v0.3.2 confirmed byte-identical legacy plans, including a helper with an unconfigured fill. |

Use the [booking configuration](../examples/next_operators/discovery.toml) with the pinned tools. Run `python scripts/check_next_operators.py --python <installed-python> --work <new-directory-outside-checkout> --artifacts <new-artifact-directory>`. On Linux, provide `--browser-libs DIRECTORY` when needed. The checker verifies both matching controls, fault bytes in the pair, one replay per operator, a missing browser observation, an unexercised comparison helper, and original file integrity.

Independent R2 appraisal reproduced three defects during development. Unlinked comparison arms now reject, duplicate removals leading to the same payload cannot inflate a score, and only explicit input targets can opt in to parsing `fill`. The reviewer confirmed the fixes, the paired native evidence, write and query blocking, rejection of a false failure attribution, the reversed Gauge trace, and the pending verdict when the budget leaves one arm incomplete. A deliberately incorrect comparison rule caused two failures in the disposable report test run.

The Windows and WSL Azure Linux native runs used the pinned Python 3.12.4, Gauge 1.6.35, GetGauge 0.5.3, Playwright 1.65.2 and Chromium 159.0.8154.6. Both passed eight verdicts, five operator replays, two negative cases and the fixture integrity check. Plan bytes, report entries, family metrics and the paired result matched across platforms.

| Gate | Command and result | Private log under `.quality/next-operators/` |
|---|---|---|
| QG-00–03 | `python scripts/check_seed.py`, `python scripts/check_foundation.py`, and `git diff --cached --check` passed. Both platforms passed 129 project and 18 script tests. Explicitly declared field and array removals also planned successfully. | `foundation-windows.log`, `foundation-linux.log`, `direct-plan.json` |
| QG-04 | `scripts/check_next_operators.py` passed on both platforms. Re-importing the stored Windows report regenerated identical HTML. | `windows-final.log`, `live-linux.log`, `cross-platform.log` |
| QG-05 | `python scripts/check_web_boundary.py` blocked the fill-triggered requests and recorded exactly two fixture reads. Bandit found zero medium or high findings. pip-audit found no known vulnerabilities in the consumer locks. The staged Gitleaks scan found no leaks. | `boundary-windows.log`, `quality-linux-final.log`, `gitleaks-staged.log` |
| QG-06 | `python scripts/check_self_assurance.py` passed. Core branch coverage was 535/564 and classifier coverage was 26/26. Mutmut 3.9.0 detected 3,145/3,931 variants. One timeout counted as a non-detection. The classifier had no survivors and the two browser-boundary survivors were present in v0.3.2. | `assure-linux.log`, `self-assurance/` |
