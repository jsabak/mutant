# NiceGUI adapter verification

Executed on 2026-12-02 in `codex/nicegui-adapter` from base `2f51bba`. R2 covers incoming routing, classification evidence and owned fixture cleanup. No release action is part of this slice. [Decision](../docs/adr/ADR-0014-nicegui-label-updates.md) · [Frozen acceptance oracle](nicegui-oracle.md)

## Observed results

On NiceGUI 4.1.0, Engine.IO opens a direct WebSocket at `/_nicegui_ws/socket.io/`. The synthetic button causes a default-namespace `42` event with `update` and a map of elements. ID `4` has `tag` `div` and its `text` changes to `Available items: 7`. Signaling traffic and outbound handler binding are kept outside the mutation. The pure and routing tests check preserved frame bytes, allowlist rejection, malformed ACK, repeated raw candidates, duplicate DOM IDs and one-shot behavior.

| Acceptance | Result |
|---|---|
| NG-01 | Both scenarios had two passing controls. The label showed `Available items: 7` and the forwarded digest equaled the upstream digest in each control. |
| NG-02 | The visibility scenario passed after one application and display of `Available items: 12`. `SURVIVED`. |
| NG-03 | The same raw frame and replacement displayed `Available items: 12` before the value assertion. Gauge exit 1 agreed with the after-step trace and the escaping `seven_items` assertion at line 68. `DETECTED`. |
| NG-04 | Target `#ng-999` produced `NO_MATCH` and the value oracle passed with 7. Closing the live socket while the page remained open produced `TRANSPORT_ERROR`. Both diagnostics applied zero replacements. Duplicate-packet and duplicate-DOM cases return `AMBIGUOUS_MATCH`. |
| NG-05 | The historical classified checkout and the current inventory CLI both completed with their expected HTTP cases. |
| NG-06 | Replay matched the exact value experiment entry and fingerprint. The stale plan returned exit 2 before creating output. The existing report command regenerated the same HTML bytes. |

All six scored samples used the same upstream digest `d14dba023938aa2ebb57808df66a8d8ed6c23e8286b997f983582c413f831e4d`. The variants shared forwarded digest `40dffc139484c64583b8d3125457c90f4f5583fd4ab3677d1d09967528489778`. The final plan fingerprint was `fae41c140356aabe37d1b66fe22730193507cd56c76896e619159e18162bd75d`. Observations precede the Gauge business steps. No full frame, socket identifiers or raw Gauge stack appears in the shareable reports. The probe observed only loopback HTTP request hosts and verified that the fixture port stopped accepting connections after both normal exit and an injected exception.

## Local gate commands

Windows x64, CPython 3.12.4, Gauge 1.6.35, plugin and GetGauge 0.5.3, Playwright 1.65.2, Chrome Headless Shell 159.0.8154.6, NiceGUI 4.1.0. The historical checkout and direct adapter probe used Playwright 1.51.0 and shell 134.0.6998.35. Research Gauge used the matching 0.5.1 plugin and GetGauge. Foundation used Ruff 0.11.13 and mypy 2.4.1. See the [toolchain and replay steps](../docs/NICEGUI.md).

Paths below are relative to the repository. Commands use their matching Python environment. Raw files under `.quality/nicegui-run` are local and ignored by Git.

| Gate | Command | Result | Artifact under `.quality/nicegui-run` |
|---|---|---|---|
| QG-00 | `python scripts/check_seed.py` and `git diff --check` | Exit 0, seed 1.0 s | `seed.log` |
| QG-01/02 | `python scripts/check_foundation.py` | Exit 0, 12.7 s, 18 script and 93 core tests | `foundation-complete.log` |
| QG-03 | `python research/multilayer_checkout.py` | Exit 0, 70.5 s | `multilayer.log` |
| QG-04 / NG-01–04, NG-06 | `python scripts/check_nicegui.py --app-python .quality/nicegui-fixture-venv/Scripts/python.exe --output .quality/nicegui-run/verified-lf` | Exit 0, 34.0 s | `verified-lf.log`, `verified-lf/` |
| QG-04 / NG-05 | `python research/classified_checkout.py` | Exit 0, 71.4 s | `http-research.log` |
| QG-04 / NG-05 | `python -m mutant.cli plan --project examples/inventory --output .quality/nicegui-run/inventory-plan.json` and `python -m mutant.cli run --project examples/inventory --plan-file .quality/nicegui-run/inventory-plan.json --output-dir .quality/nicegui-run/inventory` | Exit 0, 83.0 s together | `inventory.log`, `inventory/` |
| QG-05 | `python -m bandit -r mutant examples/nicegui_demo scripts/check_nicegui.py -ll -f json -o .quality/nicegui-run/bandit.json` | Bandit 1.8.6, exit 0, 0.8 s, no medium or high findings | `bandit.json` |
| QG-05 | `python -m pip_audit --no-deps --disable-pip -r examples/nicegui_demo/requirements.txt --format json --output .quality/nicegui-run/fixture-audit.json` | pip-audit 2.9.0, exit 0, 6.7 s, 48 packages and no known vulnerabilities reported | `fixture-audit.json` |
| QG-05 | `gitleaks git --staged --redact --no-banner` | Gitleaks 8.30.1, exit 0, no leaks reported | `gitleaks.log` |
| QG-07 | `python scripts/build_local.py .quality/nicegui-run/dist` and offline `pip install --no-deps` of the built wheel | Exit 0, 2.9 s build. Gauge workers imported the installed adapter | `build.log`, `dist/` |
| QG-08 | Independent R2 source and evidence review using `prompts/REVIEW.md` | No remaining blocking findings. Reviewer reproduced duplicate DOM ambiguity in Chromium and ran the 11 targeted tests | Local independent review |
| Compatibility and cleanup | `python .quality/nicegui-run/direct_probe.py .quality/nicegui-fixture-venv/Scripts/python.exe .quality/nicegui-run` | Exit 0, 7.3 s, Playwright 1.51.0 | `direct-1.51.log` |

Early experiments recorded missing adapter imports with an older installed wheel, NiceGUI's port-zero fallback to 8080, incompatible ADR status syntax and a CRLF difference in HTML regeneration. The verified run uses the built adapter wheel, a child-bound Uvicorn port, the accepted ADR syntax and canonical report bytes. A sandboxed Bandit launch stalled in its Windows cache. The normal cache access run completed. The broad security lint also flagged deliberate Python business assertions and subprocess calls. The subprocess review checked trusted native executable paths and argument arrays. Linux type checking passed. Live Linux execution and release gates are outside this Windows verification.
