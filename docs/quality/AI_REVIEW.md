# AI-assisted appraisal — independent, bounded, evidence-based

AI authors may make coherent but incorrect assumptions, generate tests that mirror their code, invent passing runs, or miss systemic safety defects. Use deterministic validation as the primary gate and independent AI review for residual semantic risk. The released tool contains no LLM-based classifier or runtime requirement.

## Review workflow

1. Implementer supplies a bounded packet: requirement IDs, risk tier, relevant accepted ADRs, diff, fixture truth table, test evidence including failures, assumptions and changed public contracts. Do not flood the reviewer with the entire conversation or private data.
2. Prefer a fresh review session/agent with independent context and access to actual code/evidence. Different model if practically available without new cost or unauthorized transfer. Ask it to derive counterexamples before reading the author's rationale. Do not trust a label of independence if the same context generated the answer.
3. Reviewer follows [review prompt](../../prompts/REVIEW.md). Findings must name severity, exact location, counterexample or violated invariant, reproduction and recommended deterministic check. Require concrete reasoning, not stylistic preferences or blanket praise.
4. Author triages findings: fix with regression test, reject with verifiable rationale, or defer non-blocking item with risk and issue. Block on critical/high findings and unresolved evidence gaps; medium issues that compromise acceptance are blocking. Review again after significant high-risk fixes; bound attempts by policy.
5. If independent review capability is absent, mark NOT_RUN, run a separate self-review checklist and extra adversarial/property tests; do not describe that as independent review. For R2 at release either obtain independent review or present explicit residual-risk/waiver request; deterministic safety/validity gates still mandatory. Low-risk documentation may be checked automatically without separate reviewer.

## Reviewer focus areas

- Does the tool classify false positive kills, not exercised mutants, flaky baselines, technical failures, stale plan, skipped scenarios, malformed reports and unrelated assertion failures correctly? Can the evidence prove the intervention activated?
- Is the control matched? Does the fixture oracle exist independently of the classifier? Does a test detect a deliberate incorrect classifier result? Are scores, denominators and exit statuses accurate?
- Could a mutation escape the workspace, write to originals, accidentally target an external host, mutate an outbound request, alter the application, replay a non-idempotent request, leak data or leave a process running? Can an injected HTML/log/config value trigger code execution?
- Can new consumers install and use the package without hidden dependencies, a source checkout, Codex or a human repairing paths? Is unsupported syntax visible?
- Is there unnecessary complexity, duplicated responsibility or new review burden? Is each dependency licensed, pinned and justified?

Use the reviewer to propose test cases, not to assign mutation verdicts. Convert significant counterexamples to reproducible tests. Do not ask the owner for a second manual code review if gates and evidence suffice; ask only for residual risk or required release authorization.
