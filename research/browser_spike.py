"""S4: prove delivery of one typed change to a fixed local browser fixture."""

import hashlib
import json
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

from playwright.sync_api import Browser, Page, Request, Route, expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mutant.browser_boundary import is_fixture_read, validate_body, validate_metadata

APP = Path(__file__).with_name("checkout") / "app"
INDEX = "/"
SUMMARY = "/api/summary"
UNREQUESTED_SUMMARY = "/api/unrequested-summary"


def sha256(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def observe(
    browser: Browser,
    origin: str,
    *,
    mutate: bool,
    target: str = SUMMARY,
    timeout_probe: bool = False,
    watchdog_probe: bool = False,
    exercise: Callable[[Page, dict[str, object]], None] | None = None,
) -> dict[str, object]:
    port = urlsplit(origin).port
    if not port or origin != f"http://127.0.0.1:{port}":
        raise ValueError("The research browser must target the loopback fixture")
    if target not in {SUMMARY, UNREQUESTED_SUMMARY}:
        raise ValueError("The research mutation must target a fixed fixture path")
    context = browser.new_context(service_workers="block")
    page = context.new_page()
    page.set_default_timeout(5_000)
    fetched: list[bytes] = []
    fulfilled: list[bytes] = []
    expected_headers: dict[str, str] = {}
    matched = False
    opened_index = False
    mutation_matches = 0
    summary_url = origin + SUMMARY

    def is_read(request: Request, url: str) -> bool:
        return is_fixture_read(
            request.url, request.method, request.post_data_buffer, url
        )

    def deliver(route: Route) -> None:
        nonlocal matched, mutation_matches, opened_index
        if is_read(route.request, origin + INDEX):
            if opened_index:
                route.abort()
                return
            opened_index = True
            html = (APP / "index.html").read_bytes()
            response = route.fetch(max_redirects=0, max_retries=0, timeout=5_000)
            try:
                validate_metadata(
                    response.status,
                    response.headers,
                    "text/html; charset=utf-8",
                    len(html),
                )
                validate_body(response.body(), html)
            except ValueError:
                route.abort()
                raise
            route.fulfill(response=response)
            return
        if not is_read(route.request, summary_url) or matched:
            route.abort()
            return
        matched = True
        expected = (APP / "summary.json").read_bytes()
        response = route.fetch(max_redirects=0, max_retries=0, timeout=5_000)
        try:
            validate_metadata(
                response.status, response.headers, "application/json", len(expected)
            )
            original = response.body()
            validate_body(original, expected)
        except ValueError:
            route.abort()
            raise
        fetched.append(original)
        if mutate and is_read(route.request, origin + target):
            mutation_matches += 1
            payload = json.loads(original)
            if type(payload.get("total")) is not int or payload["total"] != 90:
                raise RuntimeError("Unexpected type or value at /total")
            payload["total"] = 100
            body = (json.dumps(payload, separators=(",", ":")) + "\n").encode()
        else:
            body = original
        headers = {
            name: value
            for name, value in response.headers.items()
            if name != "content-length"
        }
        expected_headers.update(headers)
        expected_headers["content-length"] = str(len(body))
        route.fulfill(response=response, headers=headers, body=body)
        fulfilled.append(body)

    try:
        context.route("**/*", deliver)
        with page.expect_response(summary_url) as delivered:
            page.goto(origin)
        if delivered.value.all_headers() != expected_headers:
            raise RuntimeError(
                "Delivery did not preserve headers apart from the new length"
            )
        body = delivered.value.body()
        if len(fetched) != 1 or fulfilled != [body]:
            raise RuntimeError("Unexpected delivery or activation evidence")
        shown_total = page.locator("#total")
        shown_status = page.locator("#status")
        expect(shown_total).not_to_be_empty(timeout=5_000)
        expect(shown_status).not_to_be_empty(timeout=5_000)
        if watchdog_probe:
            Path("watchdog-ready.txt").write_bytes(b"browser-observed\n")
        if timeout_probe or watchdog_probe:
            page.locator("#absent-timeout-probe").wait_for(
                state="attached", timeout=60_000 if watchdog_probe else 250
            )
        observation: dict[str, object] = {
            "upstream_sha256": sha256(fetched[0]),
            "browser_sha256": sha256(body),
            "browser_total": int(shown_total.inner_text()),
            "browser_status": shown_status.inner_text(),
            "mutation_enabled": mutate,
            "mutation_target": target,
            "mutation_matches": mutation_matches,
            "mutation_applications": int(fulfilled[0] != fetched[0]),
        }
        if exercise is not None:
            exercise(page, observation)
        return observation
    finally:
        context.close()


@contextmanager
def checkout_server() -> Iterator[tuple[str, list[tuple[str, str, str | None]]]]:
    body = (APP / "summary.json").read_bytes()
    html = (APP / "index.html").read_bytes()
    requests: list[tuple[str, str, str | None]] = []

    class CheckoutHandler(BaseHTTPRequestHandler):
        timeout = 2.0

        def do_GET(self) -> None:
            requests.append(
                (self.command, self.path, self.headers.get("Content-Length"))
            )
            if self.path == SUMMARY:
                content, content_type = body, "application/json"
            elif self.path == INDEX:
                content, content_type = html, "text/html; charset=utf-8"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, format: str, *args: object) -> None:
            return

    with HTTPServer(("127.0.0.1", 0), CheckoutHandler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", requests
        finally:
            server.shutdown()
            thread.join(timeout=5)

    if (
        body != (APP / "summary.json").read_bytes()
        or html != (APP / "index.html").read_bytes()
    ):
        raise RuntimeError("The application fixture changed")


def main() -> None:
    body = (APP / "summary.json").read_bytes()
    html = (APP / "index.html").read_bytes()
    with checkout_server() as (origin, requests), sync_playwright() as playwright:
        browser = playwright.chromium.launch(timeout=15_000)
        try:
            version = browser.version
            control = observe(browser, origin, mutate=False)
            mutant = observe(browser, origin, mutate=True)
        finally:
            browser.close()
    expected_reads = [("GET", INDEX, None), ("GET", SUMMARY, None)] * 2
    if requests != expected_reads:
        raise RuntimeError(f"Expected two unchanged read pairs, observed {requests}")
    expected_mutant = body.replace(b'"total":90', b'"total":100', 1)
    if (
        control["browser_sha256"] != sha256(body)
        or mutant["browser_sha256"] != sha256(expected_mutant)
        or (control["browser_total"], mutant["browser_total"]) != (90, 100)
        or control["browser_status"] != "confirmed"
        or mutant["browser_status"] != "confirmed"
    ):
        raise RuntimeError(
            "The control must preserve bytes and the mutant must change only the total"
        )
    print(
        json.dumps(
            {
                "chromium": version,
                "control": control,
                "mutant": mutant,
                "requests": requests,
                "fixture_sha256": {"summary": sha256(body), "index": sha256(html)},
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
