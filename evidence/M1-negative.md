# M1 negative checkout results

Date 2026-11-30. Parent commit `8e0364b` on local `master`. Scope R2. The [frozen oracle](M1-negative-oracle.md) defined the expected raw outcomes before execution. This record supplies inputs for the future classifier.

| Acceptance | Trial | Gauge exit | Observed evidence |
|---|---|---:|---|
| A-05 | Unmatched route | 0 | The exact plan targeted `/api/unrequested-summary`. Chromium requested `/api/summary` and displayed 90. Both Gauge steps passed. The plan recorded zero matches and zero applications, and the delivered payload digest equaled the upstream digest. |
| A-06/A-07 control | Guarded control | 0 | The visit, precondition and total assertion all passed with 90. |
| A-06 | Failed baseline | 1 | With the mutation disabled, Chromium displayed 90 and the synthetic precondition failed. The total assertion was unreached. |
| A-06 | Missing baseline selection | 0 | Gauge reported the missing name and emitted zero scenario events. There were no step hooks, browser observation or server requests. |
| A-07 | Unrelated failure | 1 | The matched mutation applied once and Chromium displayed 100. The same precondition that failed at 90 failed at 100. Both the Gauge report and hook identified the precondition. The total assertion was unreached. |
| A-07 comparison | Guarded mutation, fault disabled | 1 | Chromium displayed 100 and the precondition passed. Only the targeted total assertion failed. This completes the four combinations of mutation and precondition fault. |
| A-08 | Missing captured report | 0 | The machine-report stream was discarded at the capture boundary. The Gauge stdout report file was absent. Both independent step records showed a pass and Chromium displayed 90. |
| A-08 | Missing captured report after delivery | 0 | Both weak-scenario step records showed a pass. Chromium displayed 100 and recorded one application. The Gauge stdout report file was absent. |
| A-08 | Browser timeout | 1 | The visit failed with an actual Playwright `TimeoutError` on the absent locator at the 250 ms operation deadline. No completed browser observation file or total assertion event was present. Gauge returned after 1.723 s. |

Every browser trial recorded exactly `GET /` and `GET /api/summary` without request bodies. All completed observations had the same upstream body digest. The fresh Gauge inputs retained their original bytes after each run. The untouched checkout application files and the original Gauge sources retained their bytes across the suite.

## Verification

Windows x64, CPython 3.12.4, Gauge 1.6.35, Gauge Python plugin and package 0.5.1, Playwright 1.51.0 and Chromium headless shell 134.0.6998.35.

| Gate or check | Command | Result | Local evidence |
|---|---|---|---|
| QG-00 | `python scripts/check_seed.py` and `git diff --check` | PASS, 0 | `.quality/qg00-m1-negative.txt`. Seed links, required files, ADRs and manifest. |
| QG-01 | `python scripts/check_foundation.py` | PASS, 0 | `.quality/qg01-m1-negative-final.txt`. Dependencies, lint, formatting, types, compilation and six seed self-tests. |
| QG-04 subset, A-05–A-08 | `python research/vertical_negative_spike.py` | PASS, outer exit 0 | 19:58:35–19:58:52 Europe/Warsaw. `.quality/m1-negative-final.txt`, SHA-256 `b16c108b25d028354bcea1fb7cea34893eb5c388be98fdbd2ed4675289ea8bfc`. Raw trial files are in `.quality/vertical-negative-odmvsipy/`. |
| QG-04 positive regression | `python research/vertical_spike.py` | PASS, outer exit 0 | 19:56:32–19:56:42 Europe/Warsaw. `.quality/m1-negative-positive-regression.txt`. All five positive trials passed. |
| S4 regression | `python research/browser_spike.py` | PASS, outer exit 0 | 19:56:31–19:56:33 Europe/Warsaw. `.quality/m1-negative-s4-regression.txt`. Verified original and changed bytes. |
| S1–S3 regression | `python research/gauge_spike.py` | PASS, outer exit 0 | 19:56:42–19:56:49 Europe/Warsaw. `.quality/m1-negative-gauge-regression.txt`. All ten runner calls matched the expected outcomes. |
| QG-08 focused R2 review | Independent review agent | No blockers after recheck | Audited final native events and hooks, both absent captured reports, exact guard failure, and all 27 copied source files. |

The initial seven-case run also passed. Its summary is `.quality/m1-negative-first.txt` and raw evidence is under `.quality/vertical-negative-yaszc_gy/`. Independent review identified that the initial matrix did not isolate the guard under mutation with the fault disabled, and only tested report loss in a control. The final run adds both cases and requires exact guard error text, exception type and source frame.

The missing report is an injected capture failure. Gauge's internal diagnostic files may still exist in the disposable run directory. The timeout evidence covers the browser operation and ordinary Gauge return. Whole-run watchdog termination, malformed reports, process crashes, flaky or skipped baselines, and full A-12/A-13 safety coverage remain unverified in this slice. No owner decision was required.
