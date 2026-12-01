# Threat model and safe execution boundary

The tool runs trusted consumer test code using an existing test runner; it is **not a security sandbox for hostile test projects**. Treat config, spec files, paths, response data and reports as untrusted input. Only run user-authorized test projects and local synthetic fixtures by default. Never use production targets or credentials for development. Do not mutate actual application code, deployed artifacts, server database or outbound requests as fault injection. User tests themselves may have ordinary business side effects; use an authorized resettable synthetic environment.

| Risk | Required mitigation and negative test |
|---|---|
| File escape / original edits | Explicit approved test root and disposable work root; resolve/validate paths, reject symlink/junction escapes, traversal, absolute paths and unexpected deletions; guard cleanup against wrong root; hashes before/after; interruption tests. |
| Arbitrary commands | Argument arrays, no `shell=True`, no eval, no executable config/deserialization; runner explicitly selected and documented; restricted environment; timeout/process-tree termination; no privileged processes. |
| External targets / SSRF / redirects | Default synthetic localhost allowlist with exact origin and path; permitted read-only GET, validate redirect behavior, no broad wildcard or arbitrary proxy; no external payload forwarding; fail closed on ambiguity. Do not claim browser network isolation solely from route rules; configure fixture/test environment to avoid other external traffic. |
| Side effects / duplicate requests | Do not replay non-idempotent requests; fixed synthetic state; declared reset per experiment; serial default; bounded body and request budget; account for route fetch redirect/retry behavior; unchanged outbound method/URL/body. |
| Confidentiality | Synthetic data; never log tokens, cookies, auth headers, secrets, full customer payloads or private paths by default; hashes and redacted excerpts; opt-in sensitive local traces with warnings; no auto upload; secret scan before commit/release. |
| Misleading results | Evidence-first conservative classifier; no exit-code-only verdicts, no LLM verdicts, distinguish activation/relevance/technical fail; negative truth cases and independent review. |
| HTML/JSON injection | Escape all report fields, no raw HTML from input, no remote scripts, validate JSON/schema and size; test hostile strings. |
| Supply chain | Pin versions and hashes where practical; verify source/license; minimal dependencies, dependency scan/SBOM, verified SHA actions, no untrusted PR secrets, least CI privileges. |
| Resource exhaustion | Time/size/mutant budgets; subprocess and browser cleanup; bounded concurrency; incomplete result if interrupted, not a successful score. |
| Public release/IP | Review tracked content and package contents; no client files/logs or environment secrets; license/notice and approval; no automatic publication. |

Record unresolved risks in an ADR or issue with severity, mitigation, owner and expiry; no release with unresolved critical/high safety defects. Use redacted local evidence. External target enablement is outside the seed's development scope and would require an explicit policy/design decision; do not ask for it merely to run PoC tests. The public tool should document safe usage in a consumer's authorized non-production environment, but must never claim it prevents arbitrary test code from accessing external systems.
