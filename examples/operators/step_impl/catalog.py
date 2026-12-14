from collections.abc import Callable

from getgauge.python import ExecutionContext, after_step, step
from playwright.sync_api import Page, sync_playwright

from mutant.instrumentation import (
    observed_page,
    record_gauge_step,
    run_playwright_helper,
)

from .checks import check_catalog
from .preferences import check_preferences
from .stock import check_stock

displayed: dict[str, str] = {}


def visit(helper: Callable[[Page], None] | None = None) -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(timeout=10_000)
        try:
            with observed_page(browser) as page:
                for field in ("order", "status", "download"):
                    displayed[field] = page.locator("#" + field).inner_text()
                displayed["count"] = str(page.locator("#products li").count())
                if helper is not None:
                    run_playwright_helper(helper, page)
        finally:
            browser.close()


@step("Open the product catalog")
def open_catalog() -> None:
    visit()


@step("Two products are displayed")
def product_count() -> None:
    assert displayed["count"] == "2", "Expected two products"


@step("Products are ordered by price")
def product_order() -> None:
    assert displayed["order"] == "Basic, Premium", "Expected ascending price order"


@step("The request is approved")
def approval() -> None:
    assert displayed["status"] == "approved", "Expected approval"


@step("The download is available")
def download() -> None:
    assert displayed["download"] == "Available", "Expected an available download"


@step("Exercise visibility and count assertions")
def catalog_assertions() -> None:
    visit(check_catalog)


@step("Exercise preference and status assertions")
def preference_assertions() -> None:
    visit(check_preferences)


@step("Exercise the stock assertion")
def stock_assertion() -> None:
    visit(check_stock)


@step("Choose country <country> and delivery method <method>")
def delivery(country: str, method: str) -> None:
    assert (country, method) == ("Poland", "Courier"), (
        "Expected courier delivery in Poland"
    )


@after_step
def capture(context: ExecutionContext) -> None:
    record_gauge_step(
        context.scenario.name,
        context.step.text,
        context.step.is_failing,
        context.step.error_message or "",
    )
