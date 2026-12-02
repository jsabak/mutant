# ADR-0013: Shared Gauge Python runner lock

- Status: Accepted
- Date: 2026-12-02

## Context

Dependabot bumped GetGauge to 0.5.3 while the provisioner still staged 0.5.1. The Gauge Python plugin expects an exactly matching GetGauge package. The offline install failed on both hosted platforms. [GitHub run](https://github.com/jsabak/mutant/actions/runs/46853685489)

## Decision

Keep the exact GetGauge version and source archive hashes in [the packaged runner lock](../../mutant/requirements-gauge-runner.txt). The top-level requirements file includes it for pip and Dependabot. Provisioning and the installed runtime read the same pin. The runtime keeps exact version checks and records the selected toolchain in campaign plans.

Provisioning accepts a PyPI source archive only when its advertised and downloaded SHA-256 values match the lock. It downloads the plugin from the exact matching official Gauge Python release, verifies the published GitHub asset digest and records the verified digest in the setup log. The plugin digest comes from upstream release metadata at provisioning time. A replacement of an upstream plugin asset can therefore change the logged digest for the same version. Missing sources or digests fail provisioning. [GitHub release asset metadata](https://docs.github.com/en/rest/releases/assets)

CI authenticates the plugin metadata request with the job's built-in read-only token to use the repository's API quota. The token is scoped to the provisioning step and the GitHub metadata request. Metadata redirects are rejected, and the token is removed from the process environment before Gauge runs. A local invocation can fetch public metadata anonymously. [GitHub REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)

## Verification

The development checks exercise a simulated version bump, invalid locks and invalid metadata. The native consumer gate installs from the staged inputs without an index and runs the fixed local campaign on Windows and Linux.
