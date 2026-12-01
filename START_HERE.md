# Start here — Codex project handoff

This is a **development seed, not a released library**. It contains project instructions, a research mandate, product/architecture specifications, quality policy, acceptance cases, ADRs and repository governance. No production code, Git history, public repository or package has been created. The selected product name is **MUTANT** (MUTANT Uncovers Testware Assumptions Nobody Tested). Package and repository identifiers are not reserved. The mascot is included in [brand assets](assets/branding/README.md).

## Start a new project

1. Extract this archive into a new, empty local directory, e.g. `D:\projects\mutant`. Open that directory as a **new Codex project**. Keep the top-level `AGENTS.md` in the project root.
2. In its terminal, run `python scripts/check_seed.py` (or `py -3 scripts/check_seed.py` on Windows). This requires only Python 3.11+ and verifies the seed's structure, document links, decision registry and gate manifest.
3. Paste the entire contents of [BOOTSTRAP_PROMPT.md](BOOTSTRAP_PROMPT.md) into a new Codex conversation. It authorizes local research, design, implementation and testing in stages, not public publication or spending money.
4. Allow Codex to initialize Git and work in small commits. If the project already has a Git repository, do not reinitialize or overwrite it. Let the agent inspect its environment and record limitations.
5. At the end of research, review **only the consolidated decision packet if one is needed**. Ordinary reversible technical decisions do not require approval.
6. After the release candidate is ready, approve repository ownership/identifier, license, artwork redistribution clearance, visibility and publication as a single decision. Codex may then publish the verified content if it has authorized GitHub access. If not, it must provide exact commands and a release checklist. Do not copy client tests, credentials or application traces into this public project.

## Read only what is needed

- [AGENTS.md](AGENTS.md) — binding operating rules for coding agents.
- [Product charter](docs/PRODUCT.md) — scope and non-goals.
- [Development roadmap](docs/ROADMAP.md) — staged deliverables and stopping conditions.
- [Costs of Quality](docs/quality/COST_OF_QUALITY.md) — human attention as the constrained resource.
- [Quality gates](docs/quality/GATES.md) — deterministic controls, AI review and approval rules.
- [ADR registry](docs/adr/README.md) — accepted constraints versus proposed designs.
- [Research plan](docs/research/REUSE_SPIKE.md) — extend, fork, reuse or build decision.
- [Project state](PROJECT_STATE.md) — maintain this across sessions.

No existing Codex conversation, model memory or paid API service is required. The eventual tool must run without an AI model and without Codex. The seed contains no credentials, client material, or proprietary fixtures.
