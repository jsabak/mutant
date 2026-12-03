# ADR-0017: Discover a Gauge spec folder as one campaign

- Status: Accepted
- Date: 2026-12-03

## Decision

Allow `spec_dir` in discovery mode for the `specs` tree and its descendants. Fixing the root to Gauge's established spec directory also keeps discovered files clear of the runner's reserved workspace filenames. Walk ordinary directories without following links and bound the traversal. Fingerprint every selected spec path and its bytes, including files with skipped scenarios. Recheck the file set at run and replay entry and after execution.

Bind generated trials to their spec and scenario. Require explicit `spec` paths for HTTP targets and Playwright helper bindings in a folder config. The runner copies and invokes only the selected spec for each trial, so equal scenario names across files remain distinct. The entire folder uses one campaign budget. The single-spec plan shape and IDs stay compatible. [Inventory verification](../../evidence/spec-folder-discovery.md)
