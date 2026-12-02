# Gauge plugin metadata HTTP 403

## Incident

On 2026-12-02, [PR #9](https://github.com/jsabak/mutant/pull/9) failed on Ubuntu 24.04 at `a80ad95` in `plugin_download()`. GitHub returned HTTP 403 to the anonymous release API request for Gauge Python `v0.5.3`, before any archives were staged. The corresponding Windows native check passed. The Ubuntu traceback recorded the status only, so rate limiting remains an inference. [Failed Ubuntu job](https://github.com/jsabak/mutant/actions/runs/46859155472/job/143383515899)

## Repair

R2, QG-00/01/04/05/07/08. The provisioning step uses the existing `contents: read` Actions token to authenticate the exact public release metadata request. The regression checks confirm that the token stays out of PyPI and download requests and Gauge subprocesses, that a redirect fails before another request, and that error output reports a rate limit only when indicated by the HTTP response. Existing version and SHA-256 checks and the offline consumer gate still apply. [Runner lock decision](../docs/adr/ADR-0013-gauge-runner-lock.md)

## Verification

- `python -m unittest discover -s scripts -p test_setup_gauge.py` failed on the pre-fix implementation and passed all 11 tests with the repair. `python scripts/check_seed.py`, Actionlint 1.7.12 and `git diff --check` exited 0.
- On Windows with CPython 3.12.4, `python scripts/check_foundation.py` exited 0 in 18.7 seconds with 17 script tests and 82 project tests. See `pr9-foundation-win.txt` under the ignored `.quality/pr-5-getgauge/` artifact directory.
- On Ubuntu 22.04.5 WSL with CPython 3.12.4, `python scripts/check_foundation.py` exited 0 in 80.8 seconds with the same test counts. See `pr9-foundation-linux-final.txt`.
- On both platforms, `python -I scripts/setup_gauge.py STAGE` installed the verified Gauge Python 0.5.3 plugin. The offline checks installed GetGauge from the hashed source archive and verified the wheel, sdist and installed CLI. `python scripts/check_consumer.py` validated all seven verdicts, including replay, the extension and campaign limits. `python -I scripts/check_web_boundary.py` exited 0 on both platforms. `report.json` and `evidence.jsonl` were byte-identical across platforms. See `pr9-setup-win.txt`, `pr9-native-win-final.txt`, `pr9-native-linux.txt` and the `pr9-win-evidence` and `pr9-linux-evidence` directories.
- On Ubuntu WSL, Bandit 1.8.6 exited 0 with no medium or high findings. `pip-audit` 2.10.1 exited 0 and found no known vulnerabilities in 15 locked consumer dependencies, including GetGauge 0.5.3. `python scripts/check_self_assurance.py` exited 0 with 96.1% core branch coverage, 26/26 classifier branches and an 82.3% mutation score. See `pr9-assurance-linux.txt` and `pr9-audit.json`.
- Gitleaks 8.30.1 reported no leaks in tracked history or the staged repair.
- The independent R2 review passed after verifying the token permissions, destination, subprocess environment, redirect handling and diagnostic redaction.
- All six hosted jobs passed on `afb8540`, including native consumer jobs on Ubuntu 24.04 and Windows. [Foundation run](https://github.com/jsabak/mutant/actions/runs/46875496123)

## Branch update regression

The branch update `ce9e8b7` restored `0.5.3` as a literal in the runtime version table. Ruff reported F401 for the resulting unused `GETGAUGE_VERSION` import on Ubuntu and Windows. The original consistency test used the current pin and could not distinguish the literal from a lock lookup. The new regression test starts a fresh interpreter with a simulated `0.5.42` version. It returned `0.5.3` before the fix and `0.5.42` after restoring the lock reference. See `pr9-merge-regression-red.txt`. [Failing Foundation run](https://github.com/jsabak/mutant/actions/runs/46876413456)

The repair restores the lock reference in the runtime and third-party notices. The product, build and provisioning code matches the hosted green revision `afb8540` byte for byte. Independent review confirmed the failing and passing behavior. Hosted validation of the follow-up commit requires a PR update.

`python scripts/check_foundation.py` exited 0 with 18 script and 82 project tests on each platform using CPython 3.12.4. The Windows run took 19.9 seconds after isolating its lint caches from the concurrent WSL run. The WSL run took 61.8 seconds. See `pr9-merge-foundation-win-final.txt` and `pr9-merge-foundation-linux.txt`.
