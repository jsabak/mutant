# Third-party dependency record

The MUTANT archives contain project sources and package metadata under [Apache-2.0](../LICENSE). The source distribution also contains the mascot artwork. Consumers provision the following Python dependencies and native tools separately.

| Component | Version | Upstream license or distribution terms |
|---|---|---|
| Gauge CLI and Gauge Python plugin | CLI 1.6.35, plugin matches the GetGauge pin | Apache-2.0 for the Gauge CLI. Gauge Python is MIT. [CLI license](https://github.com/getgauge/gauge/blob/v1.6.35/LICENSE) · [plugin releases](https://github.com/getgauge/gauge-python/releases) |
| GetGauge | See the [runner lock](../mutant/requirements-gauge-runner.txt) | MIT in the installed distribution metadata. [GetGauge releases](https://pypi.org/project/getgauge/#history) |
| Playwright Python | 1.65.2 | Apache-2.0. The upstream wheel contains its own driver and notices. [Playwright Python release](https://pypi.org/project/playwright/1.65.2/) |
| Chrome Headless Shell | 159.0.8154.6 | Provisioned by the official Playwright installer. Its upstream notices and the Chromium multi-license inventory apply to any separate browser redistribution. [Chromium source license](https://chromium.googlesource.com/chromium/src/+/main/LICENSE) |
| Baron and RedBaron | 0.10.1, 0.9.2 | LGPLv3 or later as listed in the installed distributions. The archives do not include these dependencies. |
| gRPC, protobuf and greenlet | 1.81.0, 6.33.5, 3.5.6 | Apache-2.0, BSD-3-Clause, and MIT AND PSF-2.0 respectively, as listed in the installed metadata. |
| appdirs, debugpy, rply | 1.4.4, 1.8.14, 0.7.8 | MIT, MIT, and BSD-3-Clause respectively. |
| pip, setuptools, wheel, packaging, typing-extensions | 26.3, 84.1.0, 0.46.2, 26.4, 4.16.0 | MIT, MIT, MIT, Apache-2.0 OR BSD-2-Clause, and PSF-2.0 respectively. |

The [hash-verified consumer lock](../requirements-consumer.txt) records reproducible Python dependencies. The [research lock](../requirements-gauge-spike.txt) preserves the older M1/M2 toolchain. Research inspected additional tools without vendoring their sources. [Research comparison](research/M0_FINDINGS.md)

The optional synthetic fixture installs NiceGUI 4.2.0 (MIT), FastAPI 0.165.0 (MIT), Uvicorn 0.55.0 (BSD-3-Clause) and their pinned dependencies in a separate environment. NiceGUI 4.2.0 uses `meteorjson` 3.13.0 (MPL-2.0 AND (Apache-2.0 OR MIT)). The fixture sources and dependency lock are available in the repository. [Fixture lock](../examples/nicegui_demo/requirements.txt) · [meteorjson license metadata](https://pypi.org/project/meteorjson/3.13.0/#meta)

Upstream lists two moderate `meteorjson` 3.13.0 advisories for Python object serialization. The loopback-only fixture serves fixed labels and does not serialize the affected data types. The optional dependency should be reviewed before its upstream support window ends on 2027-05-31. [Dataclass advisory](https://github.com/trailofbits/meteorjson/security/advisories/GHSA-qqhf-38q8-r27p) · [Datetime advisory](https://github.com/trailofbits/meteorjson/security/advisories/GHSA-qrww-563p-hxwh) · [Support window](https://pypi.org/project/meteorjson/3.13.0/)

The mascot has a separate provenance record documenting its generation with ChatGPT for MUTANT and the owner's direction to recolor it. [Artwork provenance](../assets/branding/README.md)
