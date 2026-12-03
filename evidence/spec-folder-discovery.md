# Gauge spec folder discovery

R2. Acceptance scope FR-01, FR-02, FR-05, A-09, A-10, A-14 and replay from A-20. Discover a bounded tree of portable `.spec` paths, retain a file-qualified source identity for each trial, and execute each trial against its selected spec in a disposable workspace. Verify the complete snapshot before a run and check it again after execution.

| Spec | Frozen expectation |
|---|---|
| `specs/inventory.spec` | Four Gauge step removals survive. The allowlisted stock-count response variant is detected. |
| `specs/archive.spec` | Its Gauge step removal survives and its allowlisted stock-count response variant is detected. Both trials have distinct IDs from the same-named scenario in `inventory.spec`. |
| `specs/queries/helper.spec` | The Playwright assertion inversion is detected and replays against the nested spec. |

## Verification on 2026-12-03

- `python -m unittest discover -s tests -p test_project.py` passed 23 tests and `python -m unittest discover -s tests -p test_safety_boundaries.py` passed 10 tests. Folder regressions cover same-named scenarios with distinct IDs, portability across checkout roots, stale plans after a file is added, cross-file binding rejection, bounded enumeration, links and case collisions.
- Windows x64 ran `mutant plan --discover`, `mutant run` and `mutant replay` using `examples/inventory/folder-discovery.toml`. The eight-trial run exited 0 in 54.6 seconds and matched the frozen verdicts. The replay reported `DETECTED` for the inversion in the nested spec. A separate evidence check verified two passing controls and an activated variant per trial, with the expected spec and scenario in every capture. See `.quality/spec-folder/windows-native.txt`, `windows-run/` and `windows-replay/`.
- Ubuntu WSL ran the same commands from an offline wheel install in a separate environment and project copy. The native run exited 0 in 141.6 seconds and nested replay in 19.3 seconds. The plan, report and evidence streams matched Windows byte for byte. Both environments used CPython 3.12.4, Gauge 1.6.35, GetGauge and Gauge Python 0.5.3, Playwright 1.65.2 and Chromium 159.0.8154.6. See `linux-native.txt`, `linux-run/` and `linux-replay/`.
- The installed Ubuntu wheel passed the original `scripts/check_consumer.py` workflow with seven single-spec verdicts, replay, stale-plan rejection, HTML, the custom extension, and the campaign limit. Its single-spec plan, report and evidence stream were byte-identical to the previous Windows run. See `manual-linux/` and `linux-native.txt`.
- `python scripts/check_seed.py`, Actionlint 1.7.12, `git diff --check` and `python scripts/check_foundation.py` passed. The Windows and Ubuntu WSL foundation runs each completed 18 script and 106 project tests. The Windows run took 17.2 seconds. See `foundation-win.txt` and `foundation-linux.txt`.
- Independent R2 review confirmed byte-identical single-spec plans for the manual, testware-discovery and HTTP-discovery configs. It found that arbitrary folder roots could collide with native scratch paths and that a case-fold collision could involve an ignored file. The planner now confines the selection to the `specs` tree and checks collisions before ignoring other entries. A follow-up verified the fixes without finding a blocking issue.
- Bandit 1.8.6 found no medium or high issues, `pip-audit` 2.10.1 found no known vulnerabilities in 15 locked consumer dependencies, and Gitleaks 8.30.1 passed on history and the staged diff. `python scripts/check_self_assurance.py` exited 0 in 197.6 seconds with 337/356 core branches covered (94.7%), 26/26 classifier branches and a mutation score of 2188/2673 (81.9%). See `gates-linux.txt`, `audit.json` and `self-assurance/`.
