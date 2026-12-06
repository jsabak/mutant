# Delivery roadmap and milestone gates

This is an evidence-led plan, not a calendar commitment. Deliver one thin vertical slice at a time. M0 determines the implementation approach; the PoC proves scientific/technical validity; the MVP proves usability by an external consumer. Scope extensions require demonstrated benefit. See [quality policy](quality/GATES.md) and [acceptance suite](quality/ACCEPTANCE.md).

| Milestone | Work and deliverables | Exit criteria |
|---|---|---|
| M0 — Foundation/reuse | Seed check; local Git; environment manifest; version and license investigation; reproducible dev commands; comparison spikes; initial CI and test skeleton; engine ADR | QG-00/01; A-00/01; evidence-backed choice, no product lock-in; explicit blockers; no unapproved publication |
| M1 — PoC vertical | Fixed localhost fixture; Gauge scenario; browser adapter; plan/run of one HTTP JSON mutant; baseline, effective/weak oracle and attribution; JSON evidence | QG-02/03/04/05 for implemented scope; A-02 through A-08, A-12/13; unchanged app and original tests verified; independent fixture oracle |
| M2 — PoC multilayer | Four testware operators (Gauge removal/argument change, Python action removal/assertion inversion); isolated copies; reachability; classification and reproducibility | Applicable M1 gates plus A-09/10/11/14/15; all five initial operators demonstrated end-to-end, supported subset documented; revisit engine ADR |
| M3 — MVP | Installable wheel/sdist; stable CLI/config; HTML/JSON; safe integration; supported grammar; timeouts/budgets; operator extension interface; replay; second synthetic scenario; docs; platform checks | All mandatory A-00–A-20 and QG-00–QG-08, according to gate manifest; clean external project consuming wheel; no untriaged blockers |
| M4 — Public release | Release candidate, third-party notices, dependency review, security policy/contact, name and license approval, clean public content, reproducibility and provenance, repository and CI protections | QG-09/10, A-21; owner approves concrete release packet; no accidental client/IP leakage; publish only authorized artifacts |

## M0 — start immediately

1. Run seed checks; record clean/dirty git state; initialize local Git if appropriate and make the seed commit.
2. Inventory available Python, Gauge CLI and Python plugin, browser, Git, package tooling and CI access. Choose supported pinned versions through minimal compatibility proof. Prefer Python 3.11+ provisionally; do not promise a support matrix before testing.
3. Evaluate reuse per `research/REUSE_SPIKE.md`: pin revisions, inspect licenses/maintenance, run the smallest representative experiments. Decide whether to extend, depend on, fork, reuse components or write a thin engine. Record a decisive ADR including why alternatives lost.
4. Bootstrap reproducible development and CI commands with real checks; update gate manifest with executable entrypoints. Create only the minimal package structure that the chosen slice needs. No empty fake gates. Set up local Git and commit coherent checkpoints.

## M1/M2 — PoC execution order

- Build a fixed synthetic checkout API/UI (local, deterministic, no real payments/accounts or credentials); lock its oracle matrix before classifier implementation. Establish a normal and weak Gauge scenario.
- Establish controls and real Gauge selection/structured events. Use one explicit HTTP JSON field target; prove actual browser delivery and control/mutant comparability. Exercise matched, unmatched, unrelated failure, no activation, no report and timeout cases.
- Implement the pure classifier and verify with independently derived data-driven cases. Run the fixed application without changing its code or deployed files; verify hashes and server-side normal response.
- Add four supported testware operators via isolated variants, not original file writes. Capture exact structural changes, binding validation and reachability. Verify original file integrity after failure and interrupt. Demonstrate repeatable plans and semantic reports.
- Evaluate whether the original reuse choice actually works; update ADR if evidence contradicts it. Report PoC results including limitations and estimated cost per mutation.

## M3 — MVP scope control

Mandatory: documented limited operator set, explicit unsupported cases, isolated local campaign and replay, structured attributable evidence, report/CLI, deterministic test harness, secure defaults, local install and independent consumer fixture. Add a cross-experiment and second scenario when the core is reliable; cross-experiment remains a labeled extension if not ready. Optional: parallel execution after reset/isolation proof, Allure adapter, additional operators. Do not silently drop mandatory criteria or add a new framework. Do not implement DOM injection unless a separate ADR proves boundary semantics and value; not required for MVP.

## M4 — release sequence

Prepare local candidate only; complete release checklist and evidence. Present one approval packet for name, owner/organization, license, visibility and concrete publication steps. If approved and authorized access exists, create or configure the repo, push reviewed branch, configure protections, and publish GitHub release. PyPI publication is separate and optional; no account or credential assumptions. If blocked by authentication/permissions, provide exact safe manual steps, not invented links. Verify remote URL, public contents and installation after actual publication.

## Backlog policy

The optional NiceGUI extension adds one local incoming label update and its reproduced Gauge workflow. Its verification is tracked separately from milestones M0–M4. [NiceGUI acceptance oracle](../evidence/nicegui-oracle.md)

Testware discovery covers Gauge step removal and Playwright text assertion inversion through the existing planner. [Inventory acceptance evidence](../evidence/discovery.md)

Behavior discovery covers configured integer alternatives in HTTP responses and configured text alternatives in the NiceGUI demo. [Behavior discovery evidence](../evidence/behavior-discovery.md)

Gauge discovery can plan a bounded spec subtree under one campaign budget. [Folder discovery evidence](../evidence/spec-folder-discovery.md)

The booking slice adds response omissions, configured fill and step order variation, and the four-condition text assertion comparison. [Decision](adr/ADR-0019-response-omissions-and-paired-assertions.md)

Keep work items small (one requirement/experiment or coherent slice); tag risk R0–R3 and acceptance IDs. No calendar estimates without measured data. Record blocked work and continue independent work. Do not over-engineer a general adapter API to support hypothetical tools. Every new dependency/feature must explain saved maintenance or verification effort versus review burden.
