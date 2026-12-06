from playwright.sync_api import Page, expect


def check_filter(page: Page) -> None:
    page.locator("#filter").fill("blue")
    expect(page.locator("#result")).to_have_text("Blue chair", timeout=500)
