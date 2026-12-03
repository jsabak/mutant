# Inventory discovery verification

R2. Acceptance scope FR-01, A-09, A-10, A-14 and the replay case of A-20. Use the existing Gauge and Playwright parsers to propose bounded, eligible edits. Export a reviewable plan, recompute it before native execution or replay, and verify both operators against the existing inventory fixture.

## Expected inventory results

The first step of each Gauge scenario is reserved for setup and browser evidence. The inventory fixture must produce these five interventions. This expectation was recorded before implementing discovery.

| Scenario | Intervention | Expected verdict |
|---|---|---|
| Stock count | Remove `Confirm the inventory is visible` | SURVIVED |
| Stock count | Remove `Stock count is "7"` | SURVIVED |
| Stock status | Remove `Stock status is "ready"` | SURVIVED |
| Reorder level | Remove `Reorder level is "3"` | SURVIVED |
| Stock helper | Invert the text assertion in `check_stock` | DETECTED |

## Verification on 2026-12-02

- `python -m unittest discover -s tests -p test_project.py` passed 18 tests. Discovery tests match the five exact sites, reproduce the plan from a second checkout root, expose ambiguous targets, reject a helper outside the snapshot, enforce opt-in and the plan limit, and reject a tampered plan before creating any run output.
- CPython 3.12.4, Gauge 1.6.35, GetGauge and Gauge Python 0.5.3, Playwright 1.65.2 and Chromium 159.0.8154.6 were used on Windows x64 and Ubuntu WSL x64. `mutant plan --discover`, `mutant run` and `mutant replay` used the inventory `discovery.toml`. Windows used the working-tree CLI with the pinned consumer environment. Ubuntu WSL installed the newly built wheel offline and ran outside the checkout against a separate copy of the fixture.
- The plans, reports and evidence streams matched byte for byte. All five verdicts matched the table above. Replaying the inversion produced one `DETECTED` verdict on each platform. The runner verified unchanged input files on each run. See `inventory-plan.json`, the `windows-run`, `linux-run`, `windows-replay` and `linux-replay` directories, and the logs under `.quality/discovery/`.
- `python scripts/check_seed.py`, `git diff --check` and `python scripts/check_foundation.py` passed. Windows and Ubuntu WSL each ran 18 script and 97 project tests. The final Windows foundation run took 11.3 seconds. The five-trial native run took 38.0 seconds on Windows and 80.6 seconds on Ubuntu WSL. The Linux native replay exited 0 in 16.2 seconds. See `foundation-win-final.txt`, `foundation-linux-final.txt`, `windows-native.txt` and `linux-native.txt`.
- The Windows offline wheel install also ran the original `scripts/check_consumer.py` workflow and passed all seven declared verdicts, replay, stale-plan rejection, HTML, the custom extension, and the campaign limit. The installed Windows CLI generated a discovery plan byte-for-byte identical to the other two plans. See `windows-manual.txt` and `windows-wheel-plan.json`.
- Independent R2 review found two gaps. The discovery-only config could not be checked with `doctor`, and ambiguous-only discovery could produce an unrunnable plan row. The follow-up verified `doctor --discover`, file and scope diagnostics for ambiguous edits, and input rejection when there are no eligible edits.
- Bandit 1.8.6 found no medium or high issues, `pip-audit` 2.10.1 found no known vulnerabilities in 15 locked consumer dependencies, and Gitleaks 8.30.1 passed on history and the staged diff. `python scripts/check_self_assurance.py` exited 0 in 121.1 seconds with 279/294 core branches covered (94.9%), 26/26 classifier branches and a mutation score of 1907/2336 (81.6%). The final run includes the plan-limit regression added after the initial mutation results. See `gates-linux-final.txt`, `audit.json` and `self-assurance-final/`.
