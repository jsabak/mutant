"""Opt-in hooks used by a synthetic Gauge project's browser and step fixtures."""

import hashlib
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import Browser, Page, Route, expect
from playwright.sync_api import TimeoutError as BrowserTimeout

from .browser_boundary import (
    DOCUMENT_HEADERS,
    MAX_BODY,
    is_fixture_read,
    validate_body,
    validate_metadata,
)
from .probe import Probe, fixture_path, loopback_origin, strict_object
from .testware import gauge_step_signature
from .workspace import read_member

CASE_FILE = "mutant-case.json"
HTML_FILE = "mutant-app.html"
API_FILE = "mutant-app.json"
BROWSER_FILE = "mutant-browser.json"
STEPS_FILE = "mutant-steps.jsonl"
ENTERED_FILE = "mutant-helper-entered"
RETURNED_FILE = "mutant-helper-returned"
LOCATORS_FILE = "mutant-locators-verified"
MARKER = b"1\n"


@contextmanager
def observed_page(browser: Browser) -> Iterator[Page]:
    """Open the configured local page and retain evidence before yielding it."""
    root = Path.cwd()
    settings = strict_object(read_member(root, CASE_FILE))
    origin = loopback_origin(settings["origin"])
    api_path = fixture_path(settings["api"])
    probe = Probe(**settings["probe"])
    enabled = settings["apply"]
    if type(enabled) is not bool:
        raise ValueError("Invalid browser intervention setting")
    html = read_member(root, HTML_FILE, limit=MAX_BODY)
    original = read_member(root, API_FILE, limit=MAX_BODY)
    changed = probe.replacement(original) if enabled else original
    expected = probe.observation(enabled)
    api_url = origin + api_path
    expected_headers: dict[str, str] = {}
    seen: set[str] = set()
    preexisting = False

    def handle(route: Route) -> None:
        nonlocal preexisting
        request = route.request
        url = request.url
        if (
            url not in {origin + "/", api_url}
            or url in seen
            or not is_fixture_read(url, request.method, request.post_data_buffer, url)
        ):
            route.abort()
            return
        seen.add(url)
        document = url != api_url
        body = html if document else original
        content_type = "text/html; charset=utf-8" if document else "application/json"
        response = route.fetch(max_redirects=0, max_retries=0, timeout=4_000)
        try:
            headers = dict(response.headers)
            if (
                document
                and {name: headers.pop(name, None) for name in DOCUMENT_HEADERS}
                != DOCUMENT_HEADERS
            ):
                raise ValueError("Unexpected synthetic document restrictions")
            validate_metadata(response.status, headers, content_type, len(body))
            validate_body(response.body(), body)
        except ValueError:
            route.abort()
            raise
        if document:
            route.fulfill(response=response)
            return
        if enabled:
            prior = page.locator(probe.locator).all_inner_texts()
            if any(
                (text.strip() if type(expected) is int else text) == str(expected)
                for text in prior
            ):
                preexisting = True
                route.abort()
                return
        expected_headers.update(response.headers)
        expected_headers["content-length"] = str(len(changed))
        route.fulfill(response=response, headers=expected_headers, body=changed)

    context = browser.new_context(service_workers="block")
    try:
        # A routed WebSocket stays local unless the handler connects it upstream.
        context.route_web_socket("**/*", lambda _socket: None)
        page = context.new_page()
        page.set_default_timeout(5_000)
        context.route("**/*", handle)
        try:
            with page.expect_response(api_url, timeout=5_000) as captured:
                page.goto(origin)
        except BrowserTimeout as error:
            if preexisting:
                raise ValueError(
                    "The replacement was already rendered before response delivery"
                ) from error
            raise
        response = captured.value
        delivered = response.body()
        if response.all_headers() != expected_headers or seen != {
            origin + "/",
            api_url,
        }:
            raise ValueError("Browser delivery was not corroborated")
        validate_body(delivered, changed)
        locator = page.locator(probe.locator)
        expect(locator).to_have_text(str(expected), timeout=4_000)
        shown = locator.inner_text()
        evidence = {
            "upstream_sha256": hashlib.sha256(original).hexdigest(),
            "delivered_sha256": hashlib.sha256(delivered).hexdigest(),
            "observed": int(shown) if type(expected) is int else shown,
            "chromium": browser.version,
            "apply": enabled,
        }
        with (root / BROWSER_FILE).open("x", encoding="utf-8") as output:
            json.dump(evidence, output)
        yield page
    finally:
        context.close()


def record_gauge_step(scenario: str, step: str, failed: bool, message: str) -> None:
    """Write an independent per-step trace from the project's Gauge after-step hook."""
    from getgauge.python import registry

    root = Path.cwd()
    settings = strict_object(read_member(root, CASE_FILE))
    allowed = {root / name for name in settings["step_sources"]}
    bindings = registry.get_infos_for(gauge_step_signature(step))
    if not bindings or len(bindings) != 1:
        raise RuntimeError("The reported Gauge step has no unique binding")
    (binding,) = bindings
    code = getattr(binding.impl, "__code__", None)
    if (
        code is None
        or Path(code.co_filename) not in allowed
        or Path(binding.file_name) != Path(code.co_filename)
    ):
        raise RuntimeError("Gauge loaded a step outside the declared run workspace")
    line = (
        json.dumps(
            {"scenario": scenario, "step": step, "failed": failed, "message": message}
        )
        + "\n"
    ).encode()
    with (root / STEPS_FILE).open("ab") as output:
        if output.tell() + len(line) > 256 * 1024:
            raise RuntimeError("Gauge step evidence exceeds its size limit")
        output.write(line)


def run_playwright_helper(helper: Callable[[Page], None], page: Page) -> None:
    """Attest the selected helper's origin and reached path in both trial sides."""
    root = Path.cwd()
    settings = strict_object(read_member(root, CASE_FILE))
    member = settings.get("helper")
    if member is None:
        helper(page)
        return
    read_member(root, member)
    code = getattr(helper, "__code__", None)
    if (
        code is None
        or Path(code.co_filename) != root / member
        or code.co_name != settings.get("scope")
    ):
        raise RuntimeError(
            "The selected Playwright helper was loaded outside the run workspace"
        )
    selectors = settings.get("locators", [])
    if any(page.locator(selector).count() != 1 for selector in selectors):
        raise RuntimeError("Both original and replacement locators must match once")
    with (root / ENTERED_FILE).open("xb") as entered:
        entered.write(MARKER)
    try:
        helper(page)
    finally:
        if selectors and all(
            page.locator(selector).count() == 1 for selector in selectors
        ):
            with (root / LOCATORS_FILE).open("xb") as verified:
                verified.write(MARKER)
    with (root / RETURNED_FILE).open("xb") as returned:
        returned.write(MARKER)
