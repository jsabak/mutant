# ADR-0013: Shared Gauge Python runner lock

- Status: Accepted
- Date: 2026-12-02

## Context

Dependabot bumped GetGauge to 0.5.3 while the provisioner still staged 0.5.1. The Gauge Python plugin expects an exactly matching GetGauge package. The offline install failed on both hosted platforms. [GitHub run](https://github.com/jsabak/mutant/actions/runs/46853685489)

## Decision

Keep the exact GetGauge version and source archive hashes in [the packaged runner lock](../../mutant/requirements-gauge-runner.txt). The top-level requirements file includes it for pip and Dependabot. Provisioning and the installed runtime read the same pin. The runtime keeps exact version checks and records the selected toolchain in campaign plans.

Provisioning accepts a PyPI source archive only when its advertised and downloaded SHA-256 values match the lock. It downloads the plugin from the exact matching official Gauge Python release, verifies the published GitHub asset digest and records the verified digest in the setup log. The plugin digest comes from upstream release metadata at provisioning time. A replacement of an upstream plugin asset can therefore change the logged digest for the same version. Missing sources or digests fail provisioning. [GitHub release asset metadata](https://docs.github.com/en/rest/releases/assets)

## Verification

The development checks exercise a simulated version bump, invalid locks and invalid metadata. The native consumer gate installs from the staged inputs without an index and runs the fixed local campaign on Windows and Linux.
