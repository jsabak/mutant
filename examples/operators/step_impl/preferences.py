from playwright.sync_api import Page, expect


def check_preferences(page: Page) -> None:
    expect(page.locator("#region")).to_have_value("DE", timeout=500)
    expect(page.locator("#save")).to_be_enabled(timeout=500)
    expect(page.locator("#submit")).to_be_disabled(timeout=500)
    expect(page.locator("#digest")).not_to_be_checked(timeout=500)
    expect(page.locator("#receipt")).to_contain_text("Payment confirmed", timeout=500)
    expect(page.locator("#faq")).to_have_attribute("aria-expanded", "true", timeout=500)
    expect(page.locator("#close")).to_have_accessible_name("Close dialog", timeout=500)
