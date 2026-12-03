# Test NiceGUI label updates with MUTANT

The synthetic stock page starts with `Available items: pending`. Clicking **Check availability** produces `Available items: 7`. The adapter changes the selected incoming update to `Available items: 12` in the variant. The Gauge visibility scenario passes and the value scenario fails at its ordinary assertion.

## Run the example

Use the MUTANT checkout and follow the [consumer installation](CONSUMER.md#install-the-local-build) to install its local build, Gauge and Chromium. Install the fixture into a separate Python environment. The example launcher starts the snapshotted app on an ephemeral loopback port and stops it after the run. Use fresh output paths with existing parent directories. [Fixture dependency lock](../examples/nicegui_demo/requirements.txt)

```powershell
python -m venv .quality/nicegui-fixture-venv
.\.quality\nicegui-fixture-venv\Scripts\python.exe -m pip install -r examples/nicegui_demo/requirements.txt
$app = '.\.quality\nicegui-fixture-venv\Scripts\python.exe'
python -m examples.nicegui_demo plan --output nicegui-plan.json
python -m examples.nicegui_demo run --plan-file nicegui-plan.json --app-python $app --output-dir nicegui-run
python -m examples.nicegui_demo diagnostics --plan-file nicegui-plan.json --app-python $app --output-dir nicegui-diagnostics
```

Read a scenario ID from `nicegui-plan.json` and pass it to the replay command. Replay uses two fresh controls for that scenario and validates the plan before starting the fixture.

```powershell
python -m examples.nicegui_demo replay --plan-file nicegui-plan.json --app-python $app --mutant ID --output-dir nicegui-replay
mutant report --input nicegui-run/report.json --output nicegui-review.html
python scripts/check_nicegui.py --app-python $app --output nicegui-verification
```

The verified full example used Windows x64, CPython **3.12.4** for both processes, Gauge **1.6.35**, the Gauge Python plugin and GetGauge **0.5.3**, Playwright Python **1.65.2**, Chrome Headless Shell **159.0.8154.6**, and NiceGUI **4.1.0**. Direct adapter use also passed with Playwright **1.51.0** and Chrome Headless Shell **134.0.6998.35** against the same fixture. Playwright introduced the required synchronous WebSocket routing API in **1.48**. [Playwright WebSocketRoute API](https://playwright.dev/python/docs/api/class-websocketroute)

## Attach to an existing test

Use the installed `mutant.nicegui` adapter in the test's own setup. Give each control and variant a fresh context and one page at the same isolated `http://127.0.0.1:PORT` origin. Keep the session free of competing WebSocket routes, service workers, extra pages and iframes. Keep the existing browser launch, teardown, action and assertion. The three hooks install the route, define the intervention window and record the screen before the assertion.

```python
from mutant.nicegui import LabelMutation, NiceGUIAdapter

mutation = LabelMutation(4, "Available items: 7", "Available items: 12")
adapter = NiceGUIAdapter(context, page, origin=origin, mutation=mutation, enabled=variant)
page.goto(origin)

adapter.arm()
page.get_by_role("button", name="Check availability").click()
observation = adapter.observe()
# Retain observation in your test's evidence before calling its normal assertion.
```

The numeric `element_id` is the part after `ng-` on the rendered label's browser ID. Inspect it in a normal synthetic session and make sure it remains stable across equivalent pages. Use complete expected and replacement strings. The [demo declaration](../examples/nicegui_demo/mutation.toml) keeps both scenarios on the same mutation. Start the target with a distinct initial label value. Use the same synthetic dataset, target, trigger and context configuration in both controls and the variant. Pass `enabled=False` for controls and `True` for the variant. Keep the adapter attached through context teardown and collect `observe()` before the relevant assertion. The adapter returns screen evidence and the consumer's runner owns assertion attribution. [Example Gauge steps](../examples/nicegui_demo/step_impl/nicegui_steps.py)

The general HTTP runner requires immutable HTML and JSON bytes, a Gauge spec or discovery subtree, explicitly listed steps and its bounded Gauge grammar. The `examples.nicegui_demo` launcher runs the NiceGUI fixture and reuses MUTANT's native Gauge evidence, classification, JSON/HTML and replay. An existing Gauge project can install the adapter and call it from its own runner.

## Discover allowlisted label updates

The [discovery config](../examples/nicegui_demo/discovery.toml) declares permitted numeric element IDs, their original text and the complete replacement strings. Discovery expands each listed alternative across the demo's two Gauge scenarios and prints the `text` field, element ID and values in the plan. The demo launcher recomputes and compares the plan before starting the application or Gauge. Pass `--config` to the launcher if you use a discovery file with a different name.

```powershell
mutant plan --discover --project examples/nicegui_demo --config discovery.toml --output nicegui-discovered.json
python -m examples.nicegui_demo run --plan-file nicegui-discovered.json --app-python $app --output-dir nicegui-discovered-run
```

For `replay`, supply the ID of the scenario and replacement you want to reproduce. The `plan --discover` command uses the fixed NiceGUI demo layout. The demo launcher executes that plan and leaves the fixture and Gauge source files unchanged.
The general `mutant plan/run/replay --project` loader requires immutable HTML and JSON bytes, one Gauge spec, explicitly listed steps and its bounded Gauge grammar. NiceGUI applications, existing project layouts, Gauge concepts and complex tables cannot be brought into that loader by adding a mutation declaration. An existing Gauge project can install and call the adapter directly using its own runner and report. The runnable `examples.nicegui_demo` launcher demonstrates how to reuse MUTANT's native Gauge evidence, classification, JSON/HTML and replay with the synthetic fixture.

## Read the evidence

`report.json` and `report.html` summarize each planned scenario. The companion `evidence.jsonl` gives each control and variant's routing status, forwarded and upstream SHA-256 digests, confirmed display text, Gauge outcome and attributed assertion location. `SURVIVED` requires verified display of 12 and a complete Gauge pass. `DETECTED` requires verified display of 12 and the expected value failure at the declared Gauge source assertion. Both verdicts require two complete controls showing 7. A complete report can include inconclusive entries. Run the acceptance checker to enforce the example's expected results.

| Transport evidence | Meaning |
|---|---|
| `PASSTHROUGH` | The control forwarded the original matching frame and confirmed the expected display. |
| `APPLIED` | The variant forwarded a changed frame and confirmed the replacement text on screen. |
| `NO_MATCH` | The selected socket connected and the observation window ended without a supported target match. |
| `AMBIGUOUS_MATCH` | Duplicate candidates in one packet or a non-unique target on screen prevent an attributed result. |
| `TRANSPORT_ERROR` | The selected connection failed to open or closed, or the test left the supported single-page scope. |
| `UNSUPPORTED_UPDATE` | A candidate update could not be parsed within the supported format and size limit. |
| `UNCONFIRMED_DELIVERY` | The adapter could not verify the label transition and its display. |

`diagnostics` reports two out-of-campaign runs. The first targets a nonexistent element and Gauge still checks the normal value. The second closes the real WebSocket while the page is open. The browser connection test leaves the app process and source unchanged. Neither diagnostic contributes to the detection rate.

## Supported wire format

The adapter routes direct Engine.IO 4 WebSockets on `/_nicegui_ws/socket.io/` at the selected loopback origin. After default namespace connection, NiceGUI sends a text frame with a `42` Socket.IO event prefix and a two-item JSON array. The first item is `update`. The second maps element IDs to update objects. In the supported `ui.label` update the entry has `tag` equal to `div` and string `text`. The adapter replaces the complete matching `text` token and preserves the remaining frame bytes. Handling is bounded to 64 KiB. [NiceGUI 4.1.0 browser handler](https://github.com/zauberzeug/nicegui/blob/v4.1.0/nicegui/static/nicegui.js)

The first eligible update after `arm()` is selected. Later complete frames are forwarded as received. Duplicate JSON fields or repeated copies of the expected text in the selected packet prevent safe replacement. This slice covers a single existing label, one page, one socket, one default namespace, direct WebSocket and synchronous Chromium. Reconnects, polling or transport upgrades, binary packets, arbitrary component fields, async Playwright and non-loopback origins are outside this compatibility claim.
