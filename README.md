# MUTANT

<p align="center"><img src="assets/branding/mutant-logo.png" alt="MUTANT: orange three-eyed mascot" width="180"></p>

**MUTANT Uncovers Testware Assumptions Nobody Tested**

*Who tests the tests?*

The mascot was generated with ChatGPT for MUTANT and recolored at the project owner's direction. [Brand assets](assets/branding/README.md)

MUTANT is a Python tool for assessing black-box test automation built with **Gauge and Playwright Python**. It mutates test specifications, test implementation, or browser-bound application observations in isolated experiments and produces reproducible, attributable evidence.

**The application is not mutated.** In behavior experiments, an unchanged application returns its normal response and a Playwright-side adapter modifies the incoming observation before it is consumed by the browser. The original test's business actions and assertions remain unchanged. The application's source, deployment and server-side behavior are out of scope.

## Getting started

Build and run the [local package and inventory example](docs/CONSUMER.md). For development, follow [START_HERE.md](START_HERE.md) and [BOOTSTRAP_PROMPT.md](BOOTSTRAP_PROMPT.md). See the [roadmap](docs/ROADMAP.md) and [project state](PROJECT_STATE.md) for verified milestones.

Use the optional browser adapter to measure whether a Gauge scenario detects a changed NiceGUI label. [NiceGUI guide](docs/NICEGUI.md)

If you installed an archive, use the source checkout from the matching [GitHub release](https://github.com/jsabak/mutant/releases) for the consumer walkthrough and examples.

The M1 [behavior classifier](mutant/classifier.py) accepts normalized evidence and returns a disposition and a reason. Run its contract tests with `python -m unittest discover -s tests -v`. The [M1 evidence report](evidence/M1-classifier.md) shows the decisions for the recorded checkout cases.

## Design and quality

See [product requirements](docs/PRODUCT.md), [architecture](docs/ARCHITECTURE.md), [experiment semantics](docs/EXPERIMENTS.md), [operator catalog](docs/OPERATORS.md), [quality gates](docs/quality/GATES.md), and [ADRs](docs/adr/README.md).

## Contributing and security

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and the [changelog](CHANGELOG.md). MUTANT is distributed under [Apache-2.0](LICENSE). Upstream terms and artwork attribution are recorded in the [third-party record](docs/THIRD_PARTY.md) and [NOTICE](NOTICE).
