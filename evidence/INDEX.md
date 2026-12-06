# Evidence index

Add actual entries per slice using the [evidence template](../docs/quality/EVIDENCE_TEMPLATE.md). Keep raw reports, traces and potentially sensitive artifacts out of Git.

| Slice | Commit | Acceptance IDs | Gate results | Redacted evidence | Residual risk |
|---|---|---|---|---|---|
| Seed import | `110692a` | A-00 | QG-00 PASS, six seed self-tests PASS | [M0 run record](M0.md) | seed integrity only |
| M0 foundation and reuse | same commit as record | A-00, A-01 | See [execution table](M0.md) | [M0 run record](M0.md) | hosted CI and Linux runtime pending |
| M1 first checkout vertical | `8e0364b` | A-02–A-04 fixture observations, part of A-12 | QG-00/01 PASS, QG-04 subset PASS | [Vertical run record](M1-vertical.md) | full acceptance pending |
| M1 negative checkout trials | `3634678` | A-05–A-08 fixture observations | QG-00/01 PASS, QG-04 subset PASS | [Negative run record](M1-negative.md) | whole-run timeout and full safety cases pending |
| M1 behavior classifier | same commit as record | A-02–A-08 normalized decision rules | QG-00/01/02 PASS, QG-04 fixture replay PASS, QG-08 reviewed | [Classifier run record](M1-classifier.md) | production evidence adapter and full M1 acceptance pending |
| M1 live classified checkout | same commit as record | A-02–A-08 live fixture observations | QG-00/01/02 PASS, QG-04 fixed checkout PASS, QG-08 reviewed | [Live run record](M1-live.md) | whole-run watchdog and full safety cases pending |
| M1 watchdog and fixture safety | same commit as record | A-08, A-12, A-13 fixed checkout | See the run record | [Safety evidence](M1-safety.md) | temporary disk budget and release binary audit remain open |
| M2 native testware proof | same commit as record | A-09, A-10, A-11, A-14, A-15 | Native Windows and Ubuntu WSL, reproducibility, cleanup and R2 review | [M2 run record](M2.md) | intentionally restricted grammar and trusted fixture |
| M3 local MVP | same commit as record | A-16–A-20 | Offline Windows and Ubuntu WSL, native extension and replay, independent mutation and R2 review | [M3 run record](M3.md) | trusted synthetic projects, local matrix |
| M4 public release | `3cf14b0` on GitHub | A-21 | Hosted PR and main checks, release assets and installation verified | [Verification](M4-verification.md), [publication decision](M4-owner-review.md) | support scope recorded in the [consumer guide](../docs/CONSUMER.md) |
| Optional NiceGUI adapter | same commit as record | NG-01–NG-06 | Native Windows controls, variants, diagnostics and replay. Independent R2 appraisal | [NiceGUI verification](nicegui.md) | One default-namespace label update. Live Linux verification is open |
| Gauge tags, descriptions and static arguments | same commit as record | A-09a–A-09c | Discovery, native variants, byte preservation and replay. Independent R1 appraisal | [Gauge syntax verification](gauge-static-syntax.md) | Bounded spec grammar and existing argument replacement policy |
| Bounded mutation operators | same commit as record | OP-01–OP-06 | Native verdicts, negative controls and replay. Independent R2 appraisal | [Operator verification](mutation-operators.md) | Fixed synthetic fixtures with response-dependent final observations |
| Booking operators and paired assertions | same commit as record | NX-01–NX-06 | Native Gauge and Playwright campaign and independent R2 appraisal | [Booking verification](next-operators.md) | Explicit response-derived observations and matched assertion arms |
