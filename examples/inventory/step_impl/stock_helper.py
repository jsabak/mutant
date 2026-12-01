from playwright.sync_api import Page, expect


def check_stock(page: Page) -> None:
    page.locator("#status").click(timeout=500)
    expect(page.locator("#stock")).to_have_text("7", timeout=500)
