# Costs of Quality — optimize owner attention, subject to risk

The owner is the scarce resource. AI execution, testing and analysis are preferred to requiring manual labor; correctness, security, reproducibility and authorization are hard constraints. The objective is **minimize expected active human minutes for a verified, maintainable deliverable**, not maximize generated code or number of checks. Time/cost figures below are operational defaults, not measured promises.

## Prevention, appraisal and failure

| Cost category | Human cost to reduce | AI / deterministic investment |
|---|---|---|
| Prevention | Repeated scope clarification, architecture rework, manual environment setup | Persistent instructions, narrow scope, ADRs, typed contracts, pinned dependencies, safe defaults, small slices, reusable fixtures and one-command checks |
| Appraisal | Manual diff review, test execution, comparison of reports | Unit/contract/integration/E2E/security checks, independent golden oracle, coverage and mutation testing of core, AI adversarial review only when useful, concise evidence packet |
| Internal failure | Debugging AI-generated regressions, reading enormous patches, repeated questions | Red-first regression, quick feedback, automatic diagnosis/fix/retest, bounded remediation, clear failure artifacts, revert unsafe changes |
| External failure | False mutation scores, missed defects, data damage, client embarrassment, supply-chain incidents | Conservative classification, fail closed, isolation, provenance, redaction, release gates, incident response and documented limitations |

Spend additional machine time where it reduces expected human effort or external risk; do not substitute a probabilistic reviewer for a deterministic check. Compute/token use is a secondary constraint; no paid API or purchase without approval.

## Operational decision rule

For material choices estimate in rough ranges: `owner minutes now + probability of rework × owner minutes to recover + probability of escaped defect × owner minutes to handle + long-term owner maintenance minutes`. Compare a thin implementation, reuse, and defer. Assess data/security/reputation/license risks separately as severity constraints; do not monetize away them. Prefer a small reversible spike when uncertainty is large. Avoid speculative features or more dependencies that make review harder. Document assumptions, not pretend precision. Example (illustrative only): a 10-minute approval every 10 routine changes wastes 100 minutes; one automated test+evidence pipeline plus a 10-minute milestone review reduces that repeated appraisal, if the pipeline is trustworthy. Conversely, requiring approval before the first public release is justified.

## Risk-tier autonomy matrix

| Tier | Examples | Default action | Human involvement |
|---|---|---|---|
| R0 — low | Docs, internal refactor with unchanged contract, formatting, test additions | Execute; deterministic checks; self-review | None |
| R1 — moderate | Operator implementation within accepted contract, CLI validation, non-breaking dependency update | Execute, affected gates, separate AI review of nontrivial changes where available; record risk | None unless unresolved/blocker |
| R2 — high | Classifier rules, workspace deletion/isolation, subprocess handling, boundary routing, secrets/redaction, public schema/exit codes, new dependency with material maintenance/security impact | Independent adversarial review plus targeted deterministic negative tests; evidence and ADR where relevant; local implementation allowed | Only material residual risk, breaking contract, gate exception or independent-review unavailability at release requires explicit decision |
| R3 — approval | Publication, license/name/owner commitment, external spend, credential handling, real or external target, destructive operation, relaxing required gate or project scope | Prepare packet; do not take action until explicitly authorized | One consolidated approval for related concrete actions; scope may still forbid the action |

The immutable SUT, synthetic/authorized target scope and evidence integrity are non-negotiable; do not seek a casual waiver of them. A user can deliberately redefine the project scope via a recorded decision, not by implicit drift.

## Avoid needless manual review

- Keep commits small, coherent and revertible; don't generate large skeletons or duplicate docs. Keep a single source of truth for thresholds and acceptance IDs. Update only affected docs. Avoid speculative abstract classes.
- Choose quick deterministic gates for every slice, slower tests for milestone/nightly/pre-release, and review high-risk semantics separately. Treat missing evidence as missing, not green.
- An agent may fix issues autonomously. Default at most two unsuccessful repair/review cycles for the same blocker, then isolate the cause, narrow scope or escalate once. Do not retry until pass. Do not ask the owner to run a command that the agent can run.
- A decision packet is at most one page: question, recommended answer, 1–2 viable alternatives, evidence, residual risk, consequences and estimated active owner minutes. Batch independent questions. No question if default is safe, reversible and documented.
- Owner reviews milestones only when a decision/risk genuinely requires it. Ordinary pull requests can be locally completed with evidence and independent review. Public repository protection policy may require a human or authorized maintainer to merge; document actual configuration.

## Measure and tune

At each milestone record owner approval/question count, estimated/observed active owner minutes (mark estimates), manual verification minutes avoided, number of review loops, escaped vs internally caught defects, unresolved risk, test duration and campaign runtime. Avoid surveillance or automatic tracking of personal activity. Compare effort to a simple baseline. Do not hide failures to improve metrics. Change gate frequency only with evidence; weakening mandatory gate policy is R3 and must be approved and documented. Stop optimizing low-value checks when their maintenance and false-positive burden exceeds prevention value, without weakening required safety/validity controls.
