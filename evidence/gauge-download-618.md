# Gauge download recovery in hosted CI

Date 2026-12-01. A-21 distribution regression, risk tier R1. The Windows native consumer job failed while downloading `gauge-python-0.5.1.zip`. GitHub followed the release URL and returned HTTP 618 with `jwt:expired`. The push workflow for the same commit passed. [Failed PR run](https://github.com/jsabak/mutant/actions/runs/46682185198) · [Passing push run](https://github.com/jsabak/mutant/actions/runs/46682174542)

Use an offline regression test to model an expired redirect, a successful replacement download, repeated expiration, a non-retriable HTTP error and an invalid checksum. Check that retries request fresh redirects from the original release endpoint and that only verified bytes reach disk. Validate the provisioning script on Windows and Linux.

The downloader now makes up to two retries for HTTP 618 from GitHub release downloads. Each retry adds a unique query parameter to the original release URL so GitHub can issue a fresh signed redirect. It closes the failed response and omits the signed URL from the traceback. The existing per-request timeout, size limit and pinned SHA-256 checks apply to every successful response before writing.

| Check | Result |
|---|---|
| CPython 3.12.4, `python -m unittest discover -s scripts -p test_setup_gauge.py -v` | Red before the change, then four passing cases. Red record in `.quality/gauge-618-red.txt`. |
| CPython 3.12.4, `python scripts/check_foundation.py` | Exit 0 on Windows and Ubuntu WSL. Each ran 10 script tests and 82 project tests. Duration 19.5 seconds on Windows and 58.2 seconds on WSL. Logs in `.quality/gauge-618-foundation-windows-final.txt` and `.quality/gauge-618-foundation-linux-final.txt`. |
| CPython 3.12.4, `python scripts/setup_gauge.py STAGE` | Exit 0 with live downloads on Windows and Ubuntu WSL. Gauge 1.6.35 and Python plugin 0.5.1 installed in 3.2 and 4.4 seconds respectively. Logs in `.quality/gauge-618-live-windows.txt` and `.quality/gauge-618-live-linux.txt`. |
| Live retry exercise | Ubuntu WSL simulated an initial 618 and the Python retry downloaded the real plugin with the expected SHA-256. The equivalent Windows Python probe reported an issuer certificate error. Windows curl verified TLS and fetched the same checksum using a fresh query. |
| `bandit scripts/setup_gauge.py --severity-level medium` | Exit 0 with zero medium or high findings. Log in `.quality/gauge-618-bandit.txt`. |
| Independent R1 review | No blocking findings. The regression test now checks the full traceback for redaction and verifies response closure after all retries. |

All six jobs passed on the second attempt of the original Dependabot commit, including the Windows native consumer and the aggregate quality gate. A hosted run with the repair requires a pull request for this change. [GitHub Actions run](https://github.com/jsabak/mutant/actions/runs/46682185198)
