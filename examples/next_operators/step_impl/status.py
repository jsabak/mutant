from playwright.sync_api import Page, expect


def check_status(page: Page) -> None:
    expect(page.locator("#status")).to_have_text("Booking confirmed", timeout=500)
