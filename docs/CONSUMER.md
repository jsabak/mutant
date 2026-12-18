# Run MUTANT with a local synthetic Gauge project

The local package runs two unmodified controls before each intervention and records results separately for response, spec and test-code experiments. It serves the fixed synthetic inputs on loopback and uses no AI service.

## Install the local build

Use CPython 3.12.4 or later in the 3.12 series, or CPython 3.13, on Windows or Linux x64. The same `py3-none-any` wheel installs on both Python versions. Use Gauge CLI 1.6.35 and Playwright 1.65.2 with Chrome Headless Shell 159.0.8154.6. The [runner lock](../mutant/requirements-gauge-runner.txt) selects the matching Gauge Python plugin and GetGauge version. Create the `.quality` directory and run the [Gauge setup script](../scripts/setup_gauge.py) with a fresh staging path. Provisioning downloads the verified assets before the offline install and campaign.

```text
python -m pip install --only-binary=:all: --require-hashes -r requirements-consumer.txt
python scripts/setup_gauge.py .quality/gauge
python -m pip install --no-index --no-build-isolation --no-deps --require-hashes --find-links .quality/gauge -r requirements-gauge-runner.txt
python -m playwright install chromium --only-shell
python scripts/build_local.py .quality/local-dist
python -m pip install --no-index --no-deps .quality/local-dist/mutant-0.4.0-py3-none-any.whl
```

Set `GAUGE_HOME` to the absolute path of `.quality/gauge/gauge-home` and add the absolute path of `.quality/gauge/bin` to the front of `PATH`. For a released wheel, use the consumer guide at its Git tag to get the matching toolchain. The `mutant` project on PyPI belongs to a different tool. Supply the preinstalled browser path through `PLAYWRIGHT_BROWSERS_PATH` when needed. For an isolated Linux host library directory, pass `--browser-libs DIRECTORY` to `doctor`, `run` and `replay`.

## Run and replay an experiment

Use the [inventory fixture](../examples/inventory/campaign.toml) with the installed command from the repository root. Choose fresh paths outside the consumer project with existing parent directories.

Generate a new plan after changing the Python version. The plan fingerprint records the exact interpreter version for reproducible replay.

```text
mutant doctor --project examples/inventory
mutant plan --project examples/inventory --output inventory-plan.json
mutant run --project examples/inventory --plan-file inventory-plan.json --output-dir inventory-run
mutant report --input inventory-run/report.json --output inventory-review.html
```

Read the experiment IDs from `inventory-plan.json` or `report.json`. To replay, pass one of those IDs to `mutant replay --project examples/inventory --plan-file inventory-plan.json --mutant ID --output-dir inventory-replay`. An edit to any declared input invalidates the plan before native execution. Replay uses fresh controls and preserves the per-trial deadline.

## Discover testware mutations

Use the [inventory discovery configuration](../examples/inventory/discovery.toml) to generate experiments for the bundled stock-checking app. It declares the source files, a browser evidence probe, and the Gauge scenario that calls the instrumented Playwright helper.

```text
mutant plan --discover --project examples/inventory --config discovery.toml --output discovered-plan.json
mutant run --project examples/inventory --config discovery.toml --plan-file discovered-plan.json --output-dir discovered-run
```

Discovery parses the selected Gauge spec offline and proposes removing one step at a time after the first step of each scenario. Keep any setup required by the scenario in that first step. For each helper listed under `discovery.playwright`, discovery proposes one inversion per supported text, visibility, or count assertion in the named function. The `run_playwright_helper` hook supplies reachability evidence during execution. The probe corroborates the unchanged browser observation during both controls and the testware variant.

Specs can contain plain description paragraphs and comma-separated `Tags:` at the specification and scenario levels. Indent continuation lines after a trailing comma, and complete the list before an executable step. MUTANT preserves this text and the original LF or CRLF endings in each variant. [Gauge specification syntax](https://docs.gauge.org/writing-specifications#tags)

Steps can contain several double-quoted static arguments, including empty values, Unicode, and URLs as text. Gauge reads `\"` and `\\` as a quote and a backslash, and `\n` and `\t` as a newline and a tab. Other backslash escapes quote the following character. An unindexed `gauge.arg.replace` declaration selects a step containing one argument. Indexed declarations identify an argument within a step with several arguments. Supply a changed, nonempty value using letters, digits, underscores, spaces, or `.,!?:-`. The mutation changes only the bytes inside the selected quotes.

The plan lists source locations and reasons for skipped scenarios and helpers. An empty set of eligible mutations is an input error. The campaign budget still limits execution. Use the same `--config` for `run` and `replay`, which verify the plan before executing it. To check the toolchain first, run `mutant doctor --discover --project examples/inventory --config discovery.toml`.

## Discover HTTP response mutations

The [HTTP discovery example](../examples/inventory/http-discovery.toml) lists the top-level integer `stock` field, its original value, and the allowed replacements for each scenario. MUTANT emits one trial per listed replacement in the declared loopback GET response. The oracle names the Gauge step and source assertion. In its failure message, `{changed}` is replaced by the selected integer. The plan includes the field, original value and replacement for each trial.

```text
mutant plan --discover --project examples/inventory --config http-discovery.toml --output http-plan.json
mutant run --project examples/inventory --config http-discovery.toml --plan-file http-plan.json --output-dir http-run
```

Omit `discovery.probe` for HTTP-only discovery. Include it to also discover testware mutations. See the [NiceGUI guide](NICEGUI.md) for allowlisted label updates.

## Discover the additional mutation operators

The [operator fixture](../examples/operators/discovery.toml) exercises the new operators with one configured local JSON response.

```text
mutant plan --discover --project examples/operators --config discovery.toml --output operator-plan.json
mutant run --project examples/operators --config discovery.toml --plan-file operator-plan.json --output-dir operator-run
mutant replay --project examples/operators --config discovery.toml --plan-file operator-plan.json --mutant ID --output-dir operator-replay
```

- `discovery.playwright` discovers inversion of the following standalone `expect(page.locator("selector"))` assertions, including their corresponding `not_to_…` forms. Each mutation changes only the matcher name and preserves the optional literal `timeout`.
  - No positional arguments for `to_be_visible()`, `to_be_enabled()`, `to_be_disabled()`, and `to_be_checked()`.
  - One string literal for `to_have_text`, `to_contain_text`, `to_have_value`, and `to_have_accessible_name`.
  - Two string literals for `to_have_attribute`, with a nonempty attribute name followed by the expected value.
  - One nonnegative integer literal for `to_have_count`.
- `discovery.locators` takes a scenario, helper `member` and `scope`, original `site`, and a `values` list of alternate ID selectors. Use an assertion-only helper and a uniquely selected text assertion. The runtime verifies both IDs match once before and after the helper. `python.pw.assert.locator.replace` edits only the selected selector literal.
- `discovery.gauge` takes a scenario, exact step text in `site`, zero-based `argument`, decoded `original` string, and allowed replacement `values`. An optional `oracle` declares an expected assertion failure. For explicit `[[experiments]]`, put `argument`, `original`, and `replacement` directly on a `gauge.arg.replace` declaration.
- HTTP `values` supports integers, strings, and booleans. Each alternative must match `original` in JSON type. When the UI renders different text, set `display` to the baseline text followed by one string per alternative. An original `true` and replacement `false` can use `display = ["Available", "Unavailable"]`.
- HTTP `swap = [0, 1]` exchanges two distinct items in the configured top-level `original` array. Use `display` to declare the visible original and changed order. `behavior.http.json.swap` preserves item contents and count. In a declared experiment, put the original and swapped arrays and the pair of rendered strings in the `probe` table.

Configure the HTTP probe against a final value that the fixture derives from the response. Shared loading or transition text can also match a DOM snapshot and is unsuitable for propagation evidence.

Set `discovery.gauge_steps = false` to omit Gauge step removal. The explicitly configured argument replacements still run when `discovery.gauge` is present. For a Playwright-only plan, configure Playwright helpers or locator alternatives and omit `discovery.gauge` and `discovery.http`. Folder campaigns use a `spec` path on each configured target.

## Discover response omissions and paired text assertions

The [booking example](../examples/next_operators/discovery.toml) configures the following operators.

| Declaration | Configuration |
|---|---|
| `[[discovery.http]]` with `remove = true` | Omit the configured top-level `field` after verifying `original`. Supply `locator`, two `display` strings and an `oracle`. |
| `[[discovery.http]]` with an integer `remove` | Delete the item at the zero-based index in the declared `original` array. Use the same observation and oracle fields. |
| `[[discovery.inputs]]` | Supply `scenario`, `member`, `scope`, the ID selector in `site`, the original literal in `original`, and distinct string `values`. The client-side helper has one literal `fill` followed by one exact text assertion. Call it with `run_playwright_helper`. |
| `[[discovery.gauge_swaps]]` | Supply `scenario`, the exact first step in `site`, its immediate successor in `next`, and an `oracle` tied to a later step. Choose action lines after the setup step. |
| `[[discovery.comparisons]]` | Supply `scenario`, `member`, `scope`, and the assertion ID selector in `site`. Its `probe` declares a string HTTP fault at that same locator. The helper has one literal `to_have_text` assertion and is called with `run_playwright_helper`. |

```text
mutant plan --discover --project examples/next_operators --config discovery.toml --output booking-plan.json
mutant run --project examples/next_operators --config discovery.toml --plan-file booking-plan.json --output-dir booking-run
mutant replay --project examples/next_operators --config discovery.toml --plan-file booking-plan.json --mutant ID --output-dir booking-replay
```

In the plan, each comparison has two experiment IDs sharing a `comparison.id`. Replaying either experiment ID repeats both arms. Leave room for both arms in `max_mutants`. The JSON and HTML reports record `DETECTION_LOST` when the exact assertion detects the fault and the weakened assertion passes with verified activation. A comparison with unfinished arms is pending. The arms contribute only to the comparison, and ordinary family thresholds use the other trials.

## Discover a folder of Gauge specs

Set `spec_dir = "specs"` in place of `spec` to discover a single campaign for the entire Gauge specs tree. You can also select a subtree such as `specs/queries`. Discovery includes nested `.spec` files, fingerprints their paths and contents, and rejects links, case collisions, and unsupported spec syntax. The current bounds are 100 specs and 2,000 inspected directory entries.

```text
mutant plan --discover --project examples/inventory --config folder-discovery.toml --output folder-plan.json
mutant run --project examples/inventory --config folder-discovery.toml --plan-file folder-plan.json --output-dir folder-run
```

The [folder config](../examples/inventory/folder-discovery.toml) uses three specs, including a nested spec and a scenario name reused in two files. Each HTTP target and Playwright binding supplies its own project-relative `spec` path. Gauge step discovery already knows the file for each candidate. The plan and native evidence carry that path alongside the scenario name and trial ID. All trials share the campaign budget. Adding, removing, renaming or editing a spec invalidates the plan. To replay a trial, use its ID with the same config and plan.

The [JSON schema](../mutant/report-v1.schema.json) describes the versioned report. The HTML shows the same dispositions, reasons and family metrics. `evidence.jsonl` contains scenario identity, the selected path and response-field pointer, corroborated browser version and payload digests, and testware edit digests. Native stack text and arbitrary payloads stay out of these artifacts.

The conditional rate uses `DETECTED / (DETECTED + SURVIVED)` in each family. Activation and conclusive coverage use all planned entries, including pending and excluded entries. A missing denominator has no rate.

## Adapt your synthetic project

Declare a Gauge spec or a discovery subtree, an explicit `step_impl/__init__.py` and the Python step modules. Use simple Markdown specs with unique headings within each file, ordinary steps and quoted literal arguments. Gauge validates original and variant bindings. Use a dedicated synchronous Playwright module with one typed helper and literal locators for Python edits.

Use `mutant.instrumentation.observed_page(browser)` around the page interaction in your browser setup. The hook opens a fresh context and observes the configured DOM field. Add an after-step hook that calls `record_gauge_step`. Wrap the selected Python helper with `run_playwright_helper(helper, page)` to prove that the copied function ran. The [example step definitions](../examples/inventory/step_impl/inventory.py) show the three hooks. For response mutations, associate the relevant Gauge step, source file, unique Python assertion and expected failure text with the intervention.

Supply immutable HTML and JSON bytes for the local server. The browser reads the page and one exact bodyless GET for the response. Behavior changes affect one top-level field and require evidence that the DOM displayed the changed value or order. The adapter blocks further HTTP routes and keeps WebSockets local. Run trusted synthetic projects and fixture code that you own. Native Python test code executes with the caller's permissions. The synthetic runtime excludes remote targets, extra Gauge plugins, external fixture assets, Gauge concepts and tables, and async Playwright.

## Limits, CI and extensions

For NiceGUI, use the standalone label adapter in your existing Gauge project or run the fixed synthetic example with its dedicated launcher. [NiceGUI guide](NICEGUI.md)

Set `seconds`, `experiment_seconds` and `max_mutants` in the `[limits]` table. An incomplete report retains pending IDs. Native cleanup can run after a deadline. An active output watchdog polls native captures and interrupts excessive output.

Configure explicit per-family thresholds with `[thresholds.behavior]`, `[thresholds.spec]` or `[thresholds.test_code]`. Values from zero to one are accepted for `detection_rate`, `activation_coverage` and `conclusive_coverage`.

| Exit | Meaning |
|---|---|
| 0 | Completed, with any configured thresholds met |
| 1 | Threshold failed |
| 2 | Invalid input or environment |
| 3 | Campaign stopped with pending experiments |

Register a local Python `ArgumentOperator` with a unique ID, integer version and pure function that changes one quoted Gauge argument. Pass its `OperatorRegistry` to `load_project`. The built-in planner checks syntax and the native runner checks binding. The configuration names only a registered identifier. See the [extension script](../examples/run_inventory_extension.py) and [its declaration](../examples/inventory/extension.toml).
