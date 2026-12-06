# ADR-0019: Response omissions and paired text assertions

- Status: Accepted
- Date: 2026-12-06

## Decision

Extend the local HTTP GET adapter with omission of one declared top-level field or one item at a declared index. Check the original value and require distinct rendered observations. For arrays, delete from the actual response sequence so the surviving items retain their order and content.

Allow two explicit adjacent Gauge action lines after setup to change order. Require a later declared assertion. Allow an exact literal Playwright fill replacement in a helper with one fill followed by one exact text assertion. Use the existing isolated source copies, matched controls and attribution rules.

Derive two linked arms of a text assertion comparison from one source site and one string response fault. The exact and substring arms each have two normal controls and one fault run. The substring arm uses the edited matcher for all three executions. Each arm uses the same prepared inputs and verifies the same change in rendered text. The exact assertion's configured locator is also the response observation locator. The initial paired helper contains only this assertion.

Serialize the linked arms and the evidence-derived comparison outcome in optional report fields. Exclude these arms from the ordinary mutation rates. A comparison is pending when an arm is pending. When both arms finish, only a detection by the exact assertion and a corroborated pass by the weakened assertion support an inferred loss of detection. Replay either ID to rerun both arms.
