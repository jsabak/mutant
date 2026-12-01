# Run the local M0 research

These fixed experiments use synthetic data. The development baseline is CPython 3.12.4 on Windows x64. The included wheel hashes also cover Linux glibc x86-64. See the [run record](../evidence/M0.md) for the verified environments.

Create a local virtual environment with `python -m venv .venv` and activate it. Run the fast checks from the repository root.

```text
python -m pip install --only-binary=:all: --require-hashes -r requirements-dev.txt
python scripts/check_seed.py
python scripts/check_foundation.py
```

## Gauge experiments S1–S3

Provision Gauge CLI 1.6.35 and the Gauge Python 0.5.1 plugin in a dedicated `GAUGE_HOME`. Obtain these from the [Gauge CLI release](https://github.com/getgauge/gauge/releases/tag/v1.6.35) and [Python plugin release](https://github.com/getgauge/gauge-python/releases/tag/v0.5.1). Set `check_updates = false` in that Gauge home's `config/gauge.properties`. Use the pinned Python runtime dependencies below. The `getgauge` release provides a source distribution. Its published hash is embedded in the URL.

```text
python -m pip install --only-binary=:all: --require-hashes -r requirements-gauge-spike.txt
python -m pip install --no-cache-dir --no-build-isolation --no-deps https://files.pythonhosted.org/packages/82/30/791d1c3925348e95c7cfbe97d3ac44f55afa3d77c9310e2a7c15b420eadc/getgauge-0.5.1.tar.gz#sha256=8e6c61ede7986aacd05bd6a871a48e000ea6601189c3128bc2aeabcf2f00c0f7
python research/gauge_spike.py
```

The runner uses the active interpreter and disables telemetry, pip index access, and screenshots. Each trial uses a fresh fixture copy and saves raw machine output and exit status under `.quality/gauge-spike-*/`. A deliberately failing scenario or validation case is a successful trial only when the reported failure matches the predefined case.

## Browser experiment S4

Set `PLAYWRIGHT_BROWSERS_PATH` to a dedicated directory such as `.quality/browsers` and use it for installation and execution. On Linux the host must have Chromium's [system dependencies](https://playwright.dev/python/docs/browsers#install-system-dependencies).

```text
python -m playwright install chromium --only-shell
python research/browser_spike.py
```

The fixture listens on an ephemeral loopback port. The experiment launches a fresh browser context per case and prints the observed value, upstream and browser body digests, and the server's method/path/body-length records.

## Integrated Gauge and Chromium experiment

After completing both setups above, run `python research/vertical_spike.py`. The harness supplies its own loopback server address. The five fixed trials each use a fresh Gauge copy, browser and server. See the [vertical evidence record](../evidence/M1-vertical.md) for the observed controls and effective and weak scenario results.

Run `python research/vertical_negative_spike.py` in the same environment for the nine fixed negative and control trials. The harness writes raw machine events, stderr, independent hooks and browser observations where available to a fresh `.quality/vertical-negative-*/` directory. The [negative evidence record](../evidence/M1-negative.md) describes the deliberate capture loss and browser deadline.

Run `python research/classified_checkout.py` for the live normalizer and classifier. The command verifies twelve verdicts and prints the run directory. Each invocation saves the captured evidence, per-run `normalized.json` files, a `runner-invocations.json` record and `verdicts.jsonl`. See the [live evidence report](../evidence/M1-live.md) and [watchdog results](../evidence/M1-safety.md).

Run `python research/multilayer_checkout.py` to validate and run the four testware operators from two independent roots. It saves the source fingerprints, planned byte edits, per-run captures, outcomes and ordered reproduction record under `.quality/multilayer-checkout-*/`. The native diagnostic runs exercise an earlier failure, a foreign helper import, an unbound spec and active cancellation. See the [M2 evidence](../evidence/M2.md).
