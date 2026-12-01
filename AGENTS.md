# Agent instructions — MUTANT

## Mission and hard constraints

Build MUTANT (MUTANT Uncovers Testware Assumptions Nobody Tested), a reusable, open-source-ready Python tool assessing Gauge + Playwright Python testware with reproducible mutation experiments. Read `docs/PRODUCT.md` and `PROJECT_STATE.md` first. All repository content, code, identifiers, comments, commit messages, user-facing docs, reports and communications are in English.

- PoC/MVP: Python, Gauge, Playwright Python only; no Robot Framework, Cucumber, TypeScript implementation, Selenium, LLM runtime, UI or distributed execution.
- Never mutate the SUT source, binaries, assets on disk, deployment, server state intentionally, outgoing request payloads, or server implementation. Behavior mutations target incoming observations at the Playwright/browser boundary; HTTP response mutation first. Do not modify real infrastructure or use production/customer systems. Use fixed synthetic local fixtures.
- Testware mutation is allowed only in isolated disposable workspaces. Never edit a consumer's original tests during a mutation run. No blanket monkey-patching, unsafe eval, shell injection, hidden network calls or automatic uploads.
- In behavior mode the original business steps and oracles remain unchanged; minimal opt-in routing/evidence hooks are acceptable and must also run in the control baseline. Do not claim zero integration effort until demonstrated.
- Build the smallest sufficient solution. Reuse an existing project or component if evidence shows lower total cost and acceptable risks. Complete the reuse spike before choosing the engine. No speculative multi-framework IR or abstraction layers.
- Preserve the selected MUTANT product identity and `#D17000` mascot palette as recorded in `docs/adr/ADR-0012-product-identity.md`. Check exact distribution identifiers and public artwork redistribution rights before publication; naming approval is not release authorization.

## Read in this order

`PROJECT_STATE.md` → `docs/PRODUCT.md` → `docs/ROADMAP.md` → `docs/adr/README.md` → relevant specifications. For every change apply `docs/quality/COST_OF_QUALITY.md`, `docs/quality/GATES.md`, and `docs/quality/AI_REVIEW.md`. Before public actions read `docs/RELEASE.md` and `docs/THREAT_MODEL.md`.

## Autonomy, Cost of Quality and decisions

Human attention is the scarce resource. Own reversible decisions and routine local tasks. Do not ask for approval of ordinary refactoring, tests, research, dependency evaluation or non-breaking design. Record material decisions in an ADR with evidence. Follow the risk tiers and escalation rules in the quality policy. Batch genuine blocking choices into one short decision packet with recommended option, evidence, consequences, and estimated human effort. Never invent approvals. No automatic public repo creation/push, paid services, license commitment, secret exposure, destructive operations, or public publishing without the owner's explicit approval of the concrete action. Continue unrelated safe work while blocked.

## Work loop — required

1. Inspect Git status and environment; protect unrelated changes. Select the next roadmap slice. Write a short implementation plan and acceptance IDs in the task/evidence record; assess risk. First slice is foundation/reuse, not product code.
2. Establish observable acceptance criteria and an independent oracle. Add or update tests, including negative tests and edge cases; for bug fixes demonstrate red before green where practical. Do not change expected outcomes to fit implementation. Freeze the fixture truth table before classifier coding.
3. Implement the smallest cohesive change. Use typed Python, explicit errors, deterministic IDs/order, bounded timeouts, portable paths, safe subprocess argument arrays and isolated cleanup. Pin reproducible development dependencies after checking compatibility and licenses.
4. Execute all applicable deterministic gates with real commands. Capture exact command, tool versions, exit status, duration, and relative artifact path. Record NOT_RUN and reason for unavailable gates; never claim PASS or use `|| true`, fabricated logs, disabled assertions, skip inflation, or coverage exclusions to get green. Fix defects, not gates.
5. Obtain independent AI review for medium/high-risk changes where possible; use `prompts/REVIEW.md`. Separate reviewer context from implementation context. If independent review is unavailable, record that and use conservative fallback; high-risk release remains blocked until its required review is available or explicitly waived under policy. An AI review cannot override a failed deterministic gate.
6. Address findings with regression tests. After two failed remediation cycles, record the blocker, narrow the scope or escalate the residual risk; never loop indefinitely. Run affected gates again.
7. Update state, evidence, roadmap, ADR and docs. Commit only verified coherent changes using descriptive English messages. No secrets/generated reports/large binaries. Do not rewrite unrelated history or force-push. Preserve failed experiments as evidence, not release claims.

## Definition of done

Acceptance IDs linked to real tests; all required applicable gates pass; no unresolved blocking review findings; no unapproved risk acceptance; reproducible run instructions; evidence stored locally with appropriate redaction; change/decision recorded; Git state understood. Required unavailable checks are blockers, not implicit waivers. Do not mark an entire milestone done for a partial slice.

## Reporting to owner

Keep updates short and decision-oriented: delivered slice, evidence summary, residual risks, next autonomous action, owner decisions (if any). Avoid asking the owner to run or read things AI can verify. Include failures, exclusions, uncertainty, costs and what was not checked. Report real results only. Keep `PROJECT_STATE.md` current before ending a session. Follow `prompts/HANDOFF.md` for a new conversation.
