"""Verify that the synthetic browser cannot contact another local listener."""

import json
import os
import tempfile
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

from mutant.instrumentation import API_FILE, CASE_FILE, HTML_FILE, observed_page
from mutant.native import _fixture
from mutant.probe import Probe
from mutant.project import load_project

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    project = load_project(ROOT / "examples/inventory", "campaign.toml")
    seen: list[str] = []

    class OtherListener(BaseHTTPRequestHandler):
        timeout = 2.0

        def do_GET(self) -> None:
            seen.append(self.path)
            self.send_error(404)

        def log_message(self, format: str, *args: object) -> None:
            return

    with (
        tempfile.TemporaryDirectory() as work,
        HTTPServer(("127.0.0.1", 0), OtherListener) as sentinel,
        _fixture(project) as (origin, requests),
        sync_playwright() as playwright,
    ):
        listener = Thread(
            target=sentinel.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        )
        listener.start()
        cwd = Path.cwd()
        try:
            os.chdir(work)
            Path(HTML_FILE).write_bytes(project.files[project.html])
            Path(API_FILE).write_bytes(project.files[project.api_source])
            Path(CASE_FILE).write_text(
                json.dumps(
                    {
                        "origin": origin,
                        "api": project.api_path,
                        "probe": asdict(Probe("stock", "#stock", 7, 12)),
                        "apply": False,
                    }
                ),
                encoding="utf-8",
            )
            browser = playwright.chromium.launch(timeout=8_000)
            try:
                with observed_page(browser) as page:
                    port = sentinel.server_port
                    result = page.evaluate(
                        """async port => {
                            new WebSocket(`ws://127.0.0.1:${port}/outside`);
                            new WebSocket(`ws://${location.host}/inside`);
                            try { await fetch(`http://127.0.0.1:${port}/outside`); }
                            catch { return "blocked"; }
                            return "allowed";
                        }""",
                        port,
                    )
                    page.wait_for_timeout(300)
            finally:
                browser.close()
        finally:
            os.chdir(cwd)
            sentinel.shutdown()
            listener.join(timeout=3)
    if (
        result != "blocked"
        or requests != [("GET", "/", None), ("GET", "/api/inventory", None)]
        or seen
    ):
        raise RuntimeError("The browser reached outside the approved two reads")
    print(
        "Verified exact two fixture reads; no HTTP or WebSocket traffic reached the other listener"
    )


if __name__ == "__main__":
    main()
