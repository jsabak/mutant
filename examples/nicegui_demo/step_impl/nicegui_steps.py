"""Gauge's business steps with opt-in transport and evidence hooks."""

import json
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path
from typing import Any

from getgauge.python import ExecutionContext, after_scenario, after_step, step
from playwright.sync_api import Page, expect, sync_playwright

from mutant.instrumentation import BROWSER_FILE, CASE_FILE, record_gauge_step
from mutant.nicegui import LabelMutation, NiceGUIAdapter
from mutant.probe import strict_object

resources = ExitStack()
page: Page
adapter: NiceGUIAdapter
settings: dict[str, Any]
chromium: str


@step("Open the availability page")
def open_availability() -> None:
    global page, adapter, settings, chromium
    settings = strict_object(Path(CASE_FILE).read_bytes())
    playwright = resources.enter_context(sync_playwright())
    browser = playwright.chromium.launch(timeout=8_000)
    resources.callback(browser.close)
    chromium = browser.version
    context = browser.new_context(service_workers="block")
    resources.callback(context.close)
    page = context.new_page()
    page.set_default_timeout(4_000)
    adapter = NiceGUIAdapter(
        context,
        page,
        origin=settings["origin"],
        mutation=LabelMutation(**settings["label"]),
        enabled=settings["enabled"],
    )
    page.goto(settings["origin"], timeout=6_000)


@step("Check availability")
def check_availability() -> None:
    if settings["disconnect"]:
        page.wait_for_function("() => window.did_handshake === true", timeout=4_000)
    adapter.arm()
    if settings["disconnect"]:
        # The diagnostic closes the live socket while leaving the page open.
        page.evaluate("() => window.socket.io.engine.transport.ws.close()")
    else:
        page.get_by_role("button", name="Check availability").click()
    observed = adapter.observe(timeout_ms=1_000 if settings["diagnostic"] else 4_000)
    with Path(BROWSER_FILE).open("x", encoding="utf-8") as evidence:
        json.dump({**asdict(observed), "chromium": chromium}, evidence)


@step("The availability label is visible")
def visible_label() -> None:
    expect(page.get_by_test_id("availability")).to_be_visible(timeout=2_000)


@step("The availability label shows seven items")
def seven_items() -> None:
    actual = page.get_by_test_id("availability").inner_text()
    assert actual == "Available items: 7", (
        f"Expected Available items: 7, observed {actual}"
    )


@after_step
def capture(context: ExecutionContext) -> None:
    record_gauge_step(
        context.scenario.name,
        context.step.text,
        context.step.is_failing,
        context.step.error_message or "",
    )


@after_scenario
def cleanup() -> None:
    resources.close()
