# Quality gates and evidence policy

The machine-readable index is [gates.json](gates.json). It is a **policy manifest**, not a claim that product checks already exist. M0 must implement commands and CI mappings for applicable checks and keep the manifest aligned. The seed checker is the only implemented initial check. No unchecked status may be reported as PASS.

## Gate matrix

| Gate | Layer / frequency | Deterministic evidence | Initial blocking criterion |
|---|---|---|---|
| QG-00 | Seed, every change | `python scripts/check_seed.py`; git diff sanity; links/ADR and gate registry | Seed check passes; no accidental scope or policy drift |
| QG-01 | Foundation, every PR/change | Reproducible environment; lock/supported versions; formatting/lint (Ruff), type checking (mypy or equivalent), Python compile, package metadata | No new failures; required checks run, no blanket ignores; real commands defined at M0 |
| QG-02 | Pure core, each affected change | Unit and contract suite, truth-table and negative tests; property tests on canonical IDs, classification, serialization | All applicable tests pass; no unexplained skips; classifier decision branches and failure partitions independently covered |
| QG-03 | Mutation operators, each affected change | Golden before/after/no-match cases, AST/CST or Gauge validation, original hash unchanged, unsupported syntax tests | Every supported operator produces the expected minimal single change; unsupported/ambiguous inputs rejected; all initial operator truth cases pass |
| QG-04 | Runtime integration, each relevant change/PR | Actual Gauge CLI/runner and Chromium; matched baseline; browser response evidence; fixed application fingerprint; failure and cleanup tests | Relevant scenario actually ran, matched activation/attribution, stable controls; no false kills; no changed original files or SUT source |
| QG-05 | Security and safety, PR/release | Secret scan; static security scan (Bandit or equivalent), dependency vulnerability scan (pip-audit or equivalent), allowlist/path/escape/malformed data/timeout/cleanup/redaction tests | No exposed secret, critical/high unmitigated issue, path escape, uncontrolled request or failed safety test; tool unavailable is a blocker for relevant phase |
| QG-06 | Self-assurance, milestone/nightly/release | Branch coverage, mutation test of own pure core using selected independent tool; review surviving mutants and exclusions | Initial targets: core branch coverage ≥90%, classifier ≥95% and all explicitly enumerated decisions, core mutation score ≥80% on scoped eligible mutants; no surviving critical classification/security mutant; no score if unavailable |
| QG-07 | Distribution and portability, MVP/release | Build wheel/sdist, metadata checks, clean venv install outside repository, real consumer Gauge test on supported Linux/Windows matrix, no network/AI runtime | All supported matrix cells pass; clean package works; no hidden checkout imports; documented unsupported platforms |
| QG-08 | AI semantic appraisal, per risk tier/milestone | Review packet, independent review findings, remediation regression and gate evidence | R2 independent review complete (or approved explicit waiver for release), no unresolved blocking findings; AI cannot overrule QG-02–07 |
| QG-09 | Release integrity, release only | Clean tracked tree, license compatibility, attribution, reproducible build metadata/hash, secret/privacy scan, artifact/install verification, CI/release protection checklist | No missing required evidence, unknown redistributability, placeholder name/contact or unapproved public action |
| QG-10 | Owner publication approval, release only | Recorded owner decision with exact repo owner/name, license, visibility and authorized action | Explicit approval; otherwise local release candidate only |

Thresholds are proposed engineering defaults, not ISTQB standards or measured project baselines. During M0 Codex may select equivalent tools, pin versions and calibrate scope/denominators with evidence. Once adopted as a mandatory policy, reducing a threshold or disabling a gate is R3. Scope exclusions must be explicit, justified and reported; generated files may be excluded only for documented reasons. Never exclude classifier/security code merely to raise coverage. No flaky retry may turn a failed gate into green without resolution and fresh evidence. Early milestone gates apply to implemented scope, not unimplemented features. QG-06 targets become required by MVP; collect preliminary metrics earlier. QG-08 is not a deterministic check; do not report it as one.

## Execution tiers

- Local fast gate: formatting, lint, types, unit/contract, changed operator golden cases, seed check. Run each cohesive change. Do not make commit hooks the only enforcement. Report precise command and exit.
- PR gate: repeat fast gate from clean checkout, relevant/full integration, security and secrets, classifier matrix, package smoke. CI jobs must be required checks for protected branches once available. Never use `continue-on-error` on mandatory gates. Avoid filtering away relevant tests.
- Nightly/milestone gate: full synthetic E2E, platform matrix, self mutation, coverage, replay and resource/cancellation tests. Nightly scheduling is optional for a small repo; milestone execution is mandatory.
- Release gate: clean install of built artifacts, full applicable matrix, license/SBOM/provenance, public content inspection, independent high-risk review, explicit approval. Release build should be from a tagged verified commit; pin actions to verified commit SHAs and minimize token permissions.

## Evidence record contract

Each gate execution produces a structured record: gate ID, scope/acceptance IDs, Git commit or dirty diff hash, environment/tool versions, exact argv or workflow/job, start/end time, exit code, result `PASS|FAIL|NOT_RUN|NOT_APPLICABLE|WAIVED`, reason, relative artifact path/hash and reviewer identity/role when relevant. `WAIVED` is not PASS; requires documented scope, expiry, residual risk and explicit approval under policy, and cannot waive immutable SUT or evidence integrity. A required unavailable check remains NOT_RUN and blocks its milestone/release. N/A only for genuinely out-of-scope checks and must be justified. Keep raw logs private/ignored; store a compact redacted evidence index under version control. Never fabricate evidence or confuse an expected failing mutant with a failed test of the tool.

## CI implementation guidance

During M0 create executable local dev entrypoints and GitHub workflows using the selected Python tooling. Suggested checks: `ruff check`, `ruff format --check`, `mypy`, `pytest` with branch coverage; `python -m build`, `twine check`, fresh environment install; dependency and secret scanners with verified versions; independent mutation tool for classifier. Verify syntax, tool flags and package versions before pinning. Use CI path filters only if proven safe, no privileged workflow for untrusted PRs, no pull_request_target execution of untrusted code, no secrets in PR jobs, fixed localhost fixture, least privileges and SHA-pinned actions. Use timeouts, cache immutable lockfile keys, artifact retention limits and sanitized logs. Windows and Linux execution may differ; document exact commands. Do not use CI as a substitute for local reproducibility.

## Gate failure policy

Repair underlying defects and add regression tests. Run failed and affected gates. Keep both failed and passing evidence. If blocked after two meaningful attempts, stop that slice, log exact failure and alternatives, proceed with safe independent work. Do not silently remove tests, adjust baselines, lower thresholds, or rerun arbitrarily. Escalate only if owner input is necessary. A milestone closes only with all mandatory criteria verified and recorded.
