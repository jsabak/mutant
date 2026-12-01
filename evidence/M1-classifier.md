# M1 behavior classifier results

Date 2026-11-30. Parent commit `3634678` on local `master`. Scope R2. The [frozen classifier oracle](M1-classifier-oracle.md) maps A-02–A-08 to normalized evidence. The [implementation](../mutant/classifier.py) consumes typed facts and returns a disposition and primary reason. The [contract suite](../tests/test_classifier.py) uses the recorded patterns plus explicitly synthetic boundary cases.

## Checkout replay

A local replay audit read the archived Gauge scenario JSONL, step hooks, browser records and harness summaries. It checked the selected run identity, correlated failures with the hook and native stack, and verified the upstream and delivered payload digests. The effective pair came from a fresh positive harness run. The weak pair combines the stored positive regression and fresh positive run. The guarded pair combines the stored final negative run and fresh negative run. Each pair had identical Gauge commands and fixture inputs, passing hooks and the same original browser observation. Both fresh harnesses returned zero.

| Raw pattern | Classifier result |
|---|---|
| Effective total assertion and guarded total assertion fail after verified delivery | `DETECTED` |
| Weak status-only assertion passes after verified delivery | `SURVIVED` |
| Effective scenario passes with a verified route miss | `NOT_EXERCISED` |
| Failed, unselected, or unreported control | `BASELINE_FAILED` |
| Precondition fault occurs with both normal and changed responses | `BASELINE_FAILED` with its actual faulty control. `INCONCLUSIVE` in the separate attribution challenge with a hypothetical eligible control. |
| Activated weak mutant has a recorded pass from hooks and no machine report | `INCONCLUSIVE` |
| Playwright timeout before the total assertion | `INCONCLUSIVE` |

## Verification

Windows x64, CPython 3.12.4, Ruff 0.11.13, mypy 1.16.1 and pytest 8.3.5. The live replay used the pinned Gauge 1.6.35, getgauge 0.5.1 and Playwright 1.51.0 with Chromium 134.0.6998.35.

| Gate or check | Command | Result | Local evidence |
|---|---|---|---|
| QG-00 | `python scripts/check_seed.py` and `git diff --check` | PASS, 0 | Seed structure and Git whitespace checks. |
| QG-01 and QG-02 | `python scripts/check_foundation.py` | PASS, 0 | 21:30:35–21:30:39 Europe/Warsaw. `.quality/qg01-m1-classifier.txt`. Dependency check, lint, formatting, types, compilation, six seed tests and 17 classifier tests. The classifier tests include an exhaustive invariant check over 12,096 evidence combinations. |
| Alternate QG-02 runner | `python -m pytest -q -p no:cacheprovider tests` with plugin autoload disabled | PASS, 0 | `.quality/qg02-m1-classifier-pytest.txt`. All 17 tests passed. The published development command uses the standard library with no added dependency. |
| QG-04 fixture replay | `python research/vertical_spike.py`, `python research/vertical_negative_spike.py`, then local `python .quality/replay_m1_classifier.py` | PASS, 0 | 21:27:05–21:27:39 for fresh captures, 21:30:35 for the replay. `.quality/m1-classifier-positive-raw.txt`, `.quality/m1-classifier-negative-raw.txt`, `.quality/m1-classifier-replay.txt`. Eleven verdict checks. |
| Directed classifier challenges | `python -m unittest discover -s tests` on five isolated faulty copies | All five caught | `.quality/m1-classifier-challenges.txt`. The suite caught acceptance of missing reports, unrelated failures, premature no-match, assumed causality and unknown delivery. Each faulty copy failed by test assertion. |
| QG-08 focused R2 review | Independent review agent and recheck | No remaining blockers | Review reproduced a premature no-match shortcut that passed the initial suite. Added contract and invariant checks catch it. Review also verified the weak and guarded control pairs. |

The initial foundation check failed type checking at the intentional raw-input injection site in a test. The test now creates a dynamic dictionary at that boundary, and final type checking passed. The replay adapter is a local audit of the fixed checkout artifacts. Production evidence normalization, whole-run watchdog termination, full A-12/A-13 safety coverage and QG-06 coverage and systematic mutation testing remain open. No owner decision was required.
