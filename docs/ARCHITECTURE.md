# Architecture — provisional, validate during M0/PoC

## Design intent

A thin deterministic experiment orchestration layer with adapters, not a new test runner. Reuse existing parser/runner/mutator capabilities where they meet the contracts. Avoid a universal AST/IR; use a small framework-neutral experiment descriptor and Gauge/Python-specific location metadata. Dependency directions are inward: domain models have no Gauge, Playwright, filesystem or subprocess dependencies.

```mermaid
flowchart TD
  CLI[CLI + config] --> Plan[Discovery and planning]
  Plan --> Core[Campaign orchestrator]
  Core --> Spec[Gauge spec adapter]
  Core --> Py[Python test-code adapter]
  Core --> Boundary[Incoming response adapter]
  Spec --> Workspace[Disposable test workspace]
  Py --> Workspace
  Core --> Run[Gauge execution adapter]
  Workspace --> Run
  Boundary --> Run
  Run --> Evidence[Structured runner + browser evidence]
  Evidence --> Verdict[Deterministic classifier]
  Verdict --> Reports[JSON / HTML reports]
```

The Gauge runner executes user tests. The browser boundary adapter installs an explicit per-context route before navigation. It receives the fixed application's normal response and returns a controlled variant. It does not modify outbound traffic or the server. An instrumentation-only baseline uses the identical route and context configuration but passes data through. The fixed fixture app stays outside the mutation workspace. No library runtime dependency on AI or Codex.

## Proposed modules and interfaces

| Component | Responsibility / contract |
|---|---|
| `domain` | Immutable descriptors: family, operator, target, occurrence, preconditions, variant, fingerprints, plan, observations, verdict. Validate schema at the boundary. |
| `discovery` | Safe selection of project-owned test paths; report unsupported syntax; never traverse symlinks outside roots. |
| `operators/gauge` | Parse narrow supported scenario grammar; validate emitted variants with real Gauge validation; preserve heading/table/concept structure or reject. |
| `operators/python` | CST/AST-backed structural recognition; known Playwright methods and call shapes; no regex replacement or eval. Avoid accidental changes to similarly named methods. |
| `operators/behavior` | Typed selectors: allowlisted origin + method + path + content type + bounded JSON pointer and occurrence. Explicit old/new types; no uncontrolled global string replacement. |
| `workspace` | Copy only allowed test project files; preserve encoding, relative paths and manifest; no symlink escapes; no mutation of original; cleanup with forensic retention option. |
| `runners/gauge` | Argument-list subprocess, scenario selection, bounded time, process tree cleanup, machine-readable results/events; distinguish runner failure from test failure. |
| `adapters/playwright` | Opt-in context/hook integration, route registration/cleanup, activation and delivery evidence, correlation IDs; sync API initially. |
| `classifier` | Pure function of validated evidence. No LLM verdicts, no success by exit status alone. |
| `reporting` | Versioned JSON; escaped HTML generated from JSON; no secrets or unredacted payloads by default; optional external formats later. |
| `cli` | `plan`, `run`, `replay`, `report`, `doctor` (proposed); explicit limits and stable exit contract. |

## Candidate repository layout

```text
src/<confirmed_package_name>/
  domain/             # pure model + classifier
  operators/          # spec, Python and incoming HTTP operators
  adapters/           # Gauge/Playwright integrations
  execution/          # isolation and scheduling
  reporting/
  cli.py
tests/
  unit/               # pure classification, plans, operators
  contract/           # schemas + adapter interfaces
  integration/        # real runner and filesystem boundaries
  e2e/                # package -> Gauge -> Chromium -> fixed app
  security/           # paths, malformed inputs, redaction, cancellation
examples/gauge_consumer/ # fixed synthetic fixture / downstream installation
scripts/              # repeatable dev commands
docs/adr/             # material design decisions
```

Do not create empty packages for possible future features. Establish the module boundaries through actual slices. Before choosing Cosmic Ray, check whether its lifecycle can guarantee workspace isolation, non-Python plans and evidence contracts. If not, reuse narrower pieces or build a small orchestrator. Before adopting LibCST or Gauge parsing dependencies, verify syntax fidelity, supported versions and licenses. No dependency is accepted merely because it appears here.

## CLI and integration

The installed local package implements the following commands. See the [standalone consumer procedure](CONSUMER.md) for a verified synthetic project and runnable examples.

```text
mutant doctor --project PROJECT
mutant plan --project PROJECT --output PLAN
mutant run --project PROJECT --plan-file PLAN --output-dir RUN
mutant replay --project PROJECT --plan-file PLAN --mutant ID --output-dir REPLAY
mutant report --input RUN/report.json --output REPORT
```

`doctor` verifies the declared project, pinned Gauge CLI/plugin and installed Chromium. Planning reads declared files offline. The consumer owns browser lifecycle and opts into a scoped context and Gauge after-step hook. The two controls and the mutant use the same instrumentation. A Git repository is optional for the consumer.

## Persistence and failure handling

For MVP a directory of versioned JSON artifacts and append-only execution records may be sufficient; decide SQLite/resume after measuring. Never deserialize executable content. Write final report atomically, distinguish interrupted/incomplete campaigns. Keep deterministic IDs independent of absolute paths, time and PID, but include normalized project-relative target and source/context fingerprint. Reject stale plans. New schema versions require explicit compatibility/migration policy and golden tests.

## Deferred architecture

No distributed workers, framework plug-ins, universal IR, LLM-assisted mutation, large service, cloud storage or GUI. Local parallelism is opt-in only after proving reset and isolation. A report extension or Gauge concept support may be added when a concrete user case and cost/benefit justify it.
