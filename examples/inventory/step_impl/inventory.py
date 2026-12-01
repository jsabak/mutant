from getgauge.python import ExecutionContext, after_step, step
from playwright.sync_api import sync_playwright

from mutant.instrumentation import (
    observed_page,
    record_gauge_step,
    run_playwright_helper,
)
from step_impl.stock_helper import check_stock

displayed: dict[str, str] = {}


@step("Open the inventory")
def open_inventory() -> None:
    displayed.clear()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(timeout=10_000)
        try:
            with observed_page(browser) as page:
                for field in ("stock", "reorder", "status"):
                    displayed[field] = page.locator("#" + field).inner_text()
        finally:
            browser.close()


@step("Confirm the inventory is visible")
def inventory_visible() -> None:
    assert displayed["status"] == "ready", "The inventory status is unavailable"


@step("Stock count is <expected>")
def stock_count(expected: str) -> None:
    actual = displayed["stock"]
    assert actual == expected, f"Expected stock {expected}, observed {actual}"


@step("Stock status is <expected>")
def stock_status(expected: str) -> None:
    actual = displayed["status"]
    assert actual == expected, f"Expected status {expected}, observed {actual}"


@step("Reorder level is <expected>")
def reorder_level(expected: str) -> None:
    actual = displayed["reorder"]
    assert actual == expected, f"Expected reorder level {expected}, observed {actual}"


@step("Exercise the inventory page helper")
def exercise_helper() -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(timeout=10_000)
        try:
            with observed_page(browser) as page:
                run_playwright_helper(check_stock, page)
        finally:
            browser.close()


@after_step
def capture(context: ExecutionContext) -> None:
    record_gauge_step(
        context.scenario.name,
        context.step.text,
        context.step.is_failing,
        context.step.error_message or "",
    )
