from playwright.sync_api import Page, expect


def exercise_playwright(page: Page) -> None:
    page.locator("#status").click(timeout=500)
    expect(page.locator("#total")).to_have_text("90", timeout=500)
