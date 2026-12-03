# Gauge tags, descriptions and static arguments

## Acceptance evidence

A-09a covers executable step selection, setup protection and byte locations. A-09b covers Gauge literal boundaries, escapes and replacement restrictions. A-09c covers native validation, campaign execution and replay. The change is R1 because it extends the supported operator grammar and retains native validation and runtime binding attestation.

Before implementation, Gauge 1.6.35 and Gauge Python 0.5.3 accepted an empty string, a whitespace-only string, URLs as text, Unicode, punctuation, and escaped quotes and backslashes. The hook reported the original spelling, and the step implementation received the decoded argument. Gauge maps `\n` and `\t` to newline and tab. Other backslash escapes consume the backslash and preserve the next character. Gauge rejected an open quote on line 4. The new planner tests failed against the original MUTANT parser and passed after the change. [Pinned Gauge parser](https://github.com/getgauge/gauge/blob/v1.6.35/parser/stepParser.go)

The independent review reproduced two cases where native behavior could diverge from the plan. Deleting a step just after a comma-continued tag line could turn subsequent prose into a tag. An overlong line could truncate the native spec without a nonzero exit. The parser now rejects both cases. Gauge accepted 65,536 bytes including LF or CRLF and 65,535 bytes at EOF without a newline. Replacement checks the edited line against the same limit. The reviewer rechecked the fixes and independently exercised six literal forms through the real Gauge hook.

The synthetic catalog used spec and scenario tags, descriptions, Unicode and escaped literals, and an address represented as text. `plan --discover` found only lines 14, 16 and 17. Line 13 was the setup step. For both LF and CRLF, the expected deletion removed one complete step line and the expected replacement changed only the bytes inside one pair of quotes. Direct `gauge validate --machine-readable` passed for the originals and both variants. The fixture inputs retained their original hashes. Native campaigns checked the actual spec and scenario tags in Gauge hooks.

## Local results

| Check | Result | Local artifacts under `.quality/gauge-static-syntax/` |
|---|---|---|
| Windows and Ubuntu WSL Foundation | PASS. `scripts/check_seed.py` and `scripts/check_foundation.py` verified seed, lint, formatting, types, compilation and 131 tests per platform under Python 3.12.4. | `foundation-win-final.txt`, `foundation-linux.txt` |
| Windows and Ubuntu WSL native catalog | PASS. Three discovered removals survived. The declared removal survived and the address replacement was detected. Replays matched the corresponding removal and replacement verdicts. Two controls passed for each experiment. The plan JSON, variant bytes and run and replay reports matched across both platforms. | `live-windows-final.txt`, `live-linux-retry.txt`, `windows-final/`, `linux-final/`, `platform-matching-sha256.txt` |
| Windows consumer and NiceGUI regressions | PASS. The installed-wheel consumer verified seven inventory verdicts, replay, the extension and the campaign limits. The NiceGUI example passed NG-01–NG-04 and NG-06. | `windows-standard/`, `nicegui-windows.txt` |
| Security appraisal | PASS. Bandit reported zero medium or high findings. The hash-locked consumer dependency audit reported no known vulnerabilities. The staged Gitleaks scan found no leaks. | `quality-linux.txt`, `audit.json`, `gitleaks-staged.txt` |
| Independent self-assurance | PASS. Core branch coverage was 359/380 (94.5%) and classifier branch coverage was 26/26. Mutmut killed 2,299 of 2,801 mutants (82.1%). The one timeout was included in the denominator. | `quality-linux.txt`, `self-assurance/coverage.json`, `self-assurance/mutation.json` |
| Gauge grammar and scanner oracles | PASS. Pinned native toolchain, exact escape values, missing-quote diagnostic and byte thresholds. | `gauge-validate.txt`, `gauge-invalid.txt`, `line-limit-summary.txt` |
