from playwright.sync_api import Page, expect


def check_catalog(page: Page) -> None:
    expect(page.locator("#status")).to_be_visible(timeout=500)
    expect(page.locator("#products li")).to_have_count(2, timeout=500)
