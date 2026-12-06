from contextlib import ExitStack

from getgauge.python import ExecutionContext, after_scenario, after_step, step
from playwright.sync_api import Page, sync_playwright

from mutant.instrumentation import (
    observed_page,
    record_gauge_step,
    run_playwright_helper,
)

from .filter import check_filter
from .status import check_status

resources = ExitStack()
page: Page


@step("Open the booking preview")
def open_preview() -> None:
    global page
    playwright = resources.enter_context(sync_playwright())
    browser = playwright.chromium.launch(timeout=10_000)
    resources.callback(browser.close)
    page = resources.enter_context(observed_page(browser))


@step("Friday is the delivery date")
def check_date() -> None:
    assert page.locator("#date").inner_text() == "Friday", "Expected Friday"


@step("The booking heading is displayed")
def check_heading() -> None:
    assert page.locator("#booking-title").inner_text() == "Booking preview", (
        "Expected the booking heading"
    )


@step("Two slots are offered")
def check_count() -> None:
    assert page.locator("#slots li").count() == 2, "Expected two slots"


@step("Some slots are offered")
def check_nonempty() -> None:
    assert page.locator("#slots li").count() > 0, "Expected at least one slot"


@step("Check the blue filter")
def filter_results() -> None:
    run_playwright_helper(check_filter, page)


@step("Choose EUR")
def choose_currency() -> None:
    page.locator("#currency").select_option("EUR")


@step("Calculate the price preview")
def calculate() -> None:
    page.locator("#calculate").click()


@step("The preview uses EUR")
def check_preview() -> None:
    assert page.locator("#preview").inner_text() == "10 EUR", "Expected the EUR preview"


@step("Check the booking confirmation")
def check_confirmation() -> None:
    run_playwright_helper(check_status, page)


@after_step
def capture(context: ExecutionContext) -> None:
    record_gauge_step(
        context.scenario.name,
        context.step.text,
        context.step.is_failing,
        context.step.error_message or "",
    )


@after_scenario
def close_browser() -> None:
    resources.close()
