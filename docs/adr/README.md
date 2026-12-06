# Architecture decision records

Accepted records encode explicit owner constraints or methodological invariants for the seed. Proposed records are provisional design defaults to be validated; they are not owner approvals or implementation claims. Update with evidence and date; supersede rather than silently erase prior decisions. Use [the ADR template](TEMPLATE.md).

| ADR | Status | Decision |
|---|---|---|
| [ADR-0001](ADR-0001-scope-python-gauge-playwright.md) | Accepted | Scope: Python, Gauge and Playwright Python |
| [ADR-0002](ADR-0002-immutable-sut-incoming-boundary.md) | Accepted | Immutable SUT and incoming browser-observation boundary |
| [ADR-0003](ADR-0003-human-cost-quality.md) | Accepted | Costs of Quality and AI-first evidence |
| [ADR-0004](ADR-0004-experiment-families.md) | Accepted | Separate experiment families and interpretations |
| [ADR-0005](ADR-0005-isolation-reproducibility.md) | Accepted | Isolation, reproducibility and trustworthy execution |
| [ADR-0006](ADR-0006-reuse-engine.md) | Accepted | Thin Python orchestrator using native Gauge and Playwright |
| [ADR-0007](ADR-0007-toolchain-parser-adapter.md) | Proposed | Toolchain and parser/adapter strategy |
| [ADR-0008](ADR-0008-classification-evidence.md) | Proposed | Evidence schema, verdicts and metrics |
| [ADR-0009](ADR-0009-workspace-runner.md) | Proposed | Workspace and Gauge integration design |
| [ADR-0010](ADR-0010-public-release-license.md) | Accepted | Public distribution, name and license |
| [ADR-0011](ADR-0011-quality-thresholds-ci.md) | Proposed | Initial quality thresholds and CI frequencies |
| [ADR-0012](ADR-0012-product-identity.md) | Accepted | MUTANT product identity and mascot |
| [ADR-0013](ADR-0013-gauge-runner-lock.md) | Accepted | One GetGauge lock for the Python plugin, package and runtime |
| [ADR-0014](ADR-0014-nicegui-label-updates.md) | Accepted | Incoming NiceGUI label updates at the Playwright WebSocket boundary |
| [ADR-0015](ADR-0015-testware-discovery.md) | Accepted | Offline discovery of bounded Gauge and Playwright testware mutations |
| [ADR-0016](ADR-0016-behavior-discovery.md) | Accepted | Offline expansion of allowlisted HTTP and NiceGUI response mutations |
| [ADR-0017](ADR-0017-spec-folder-discovery.md) | Accepted | File-qualified Gauge discovery across a bounded spec tree |
| [ADR-0018](ADR-0018-bounded-mutation-operators.md) | Accepted | Typed HTTP observations and bounded Gauge and Playwright targets |
| [ADR-0019](ADR-0019-response-omissions-and-paired-assertions.md) | Accepted | Response omissions, local testware edits and paired text assertion evidence |
