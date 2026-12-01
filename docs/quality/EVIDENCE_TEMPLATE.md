# Evidence record template

Create a compact record per cohesive slice. Raw logs/results go in ignored `.mutation/` or `.quality/`; only sanitized summary/relative paths/hashes committed. Do not embed client values. IDs and results are placeholders below, not evidence.

```text
Slice / date / branch / commit or dirty diff hash:
Requirements and acceptance IDs:
Risk tier and rationale:
Scope and explicit exclusions:
Tool versions / platform / fixture fingerprint:
Input/plan fingerprint and reproducibility command:
Gate ID | exact command | exit | result | elapsed | artifact path/hash | reason
Review role/session (independence and limitations):
Findings / fix / regression test / disposition:
Failure evidence retained:
Remaining risks / blocked checks / waivers (approval + expiry):
Owner active minutes (observed/estimated), questions, review loops:
Decision/ADR links:
Next action:
```

For experiments retain baseline(s), planned mutation descriptor, materialization diff or route evidence, activation and delivery proof, runner and step/assertion events, raw outcome, attribution, classifier version and verdict, count reconciliation, cleanup and original hashes. A failed gate is evidence too. Do not publish logs without inspecting/redacting them. For interrupted runs, mark incomplete and preserve partial record. Never claim a hypothetical command ran.
