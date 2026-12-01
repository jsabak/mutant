# M1 first Gauge and Chromium vertical slice

Date 2026-11-30. Based on M0 commit `2780d46` on local `master`. Risk R2. The [predefined fixture oracle](M1-vertical-oracle.md) covers A-02–A-04 for the fixed checkout and part of A-12. The experiment uses a new disposable Gauge workspace, an ephemeral loopback server and a fresh Chromium launch per trial. It checks the selected spec and scenario, the runner's failure details, the after-step hook, the exact received payload digest and the server's read observations.

## Observed results

| Trial | Browser total | Gauge exit | Observed steps | Gauge duration |
|---|---:|---:|---|---:|
| Effective control 1 | 90 | 0 | Visit passed. Total check passed. | 3.653 s |
| Effective control 2 | 90 | 0 | Visit passed. Total check passed. | 3.043 s |
| Effective mutant | 100 | 1 | Visit passed. Only `Displayed total is "90"` failed, with observed 100. | 2.940 s |
| Weak control | 90 | 0 | Visit passed. Confirmation check passed. | 2.984 s |
| Weak mutant | 100 | 0 | Visit passed. Confirmation check passed with browser status `confirmed`. | 4.508 s |

The server sent the same fixture bytes in all five trials. It recorded one GET of the page and one GET of the summary, both without request bodies, per trial. The body received by Chromium had the expected SHA-256 in each case. Both synthetic application files and the original Gauge manifest, specs and step source remained byte-identical. The materialized Gauge source copies also retained their bytes.

## Verification

Environment as in [M0](M0.md), including Windows x64, CPython 3.12.4, Gauge 1.6.35 and Python plugin 0.5.1, Playwright 1.51.0 and Chromium headless shell 134.0.6998.35.

| Gate or check | Command | Result | Local evidence |
|---|---|---|---|
| QG-00 | `python scripts/check_seed.py` | PASS, 0 | 19:39:53–19:39:54 Europe/Warsaw. `.quality/qg00-m1.txt`. Required files, local links, ADRs and manifest. |
| QG-01 | `python scripts/check_foundation.py` | PASS, 0 | Final rerun 19:39:54–19:40:00 Europe/Warsaw. Earlier snapshot `.quality/qg01-m1-initial.txt`. Clean development environment, eight sources checked, six seed self-tests. |
| QG-04 subset A-02–A-04 | `python research/vertical_spike.py` | PASS, 0 | 19:38:07–19:38:27 Europe/Warsaw. `.quality/m1-vertical-initial.txt`, SHA-256 `6c07ba2fa88e7f57c5d36531a84905a9c1344d77043af11eb0e3973e72386b75`. Per-run events, hook JSONL and browser evidence in `.quality/vertical-spike-x9_1gyy1/`. |
| QG-04 repeat | `python research/vertical_spike.py` | PASS, 0 | 19:40:48–19:41:01 Europe/Warsaw. `.quality/m1-vertical-repeat.txt` includes the outer Python exit after the final original-byte comparisons. Raw evidence in `.quality/vertical-spike-xg2ub2tx/`. |
| S4 regression | `python research/browser_spike.py` | PASS, 0 | 19:38:07–19:38:10 Europe/Warsaw. `.quality/s4-browser-v3.txt`. Exact changed bytes and original upstream responses reconfirmed after sharing the fixture. |
| QG-08 focused R2 review | Independent review agent | No blocking findings | Audited the five raw event sets and verified both digests, all 15 materialized Gauge input files, precise failure attribution and unchanged S4 observations. Offline route checks rejected external origin, URL variants, wrong method, request body and duplicate match. |

The orchestrator supplies the address of its own loopback fixture. Direct manual Gauge invocation with an operator-supplied port is outside this experiment. The observation step expects a rendered integer total. The weak result establishes the status assertion's insensitivity to the fixed integer mutation from 90 to 100.

QG-02, QG-03 and full QG-04/05 remain open for M1. The product classifier, unmatched route, unstable or invalid baseline, unrelated failure, missing report, timeout, and full A-12/A-13 negatives remain follow-up work. Owner questions and approvals requested for technical choices: zero. Manual verification time saved was not measured.
