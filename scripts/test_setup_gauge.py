"""Regression tests for GitHub release asset downloads."""

import hashlib
import tempfile
import unittest
from email.message import Message
from io import BytesIO
from pathlib import Path
from traceback import format_exception
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlsplit

from setup_gauge import GETGAUGE_SHA256, GETGAUGE_URL, PLUGIN_VERSION, download

from mutant.project import VERSIONS

RELEASE = (
    "https://github.com/getgauge/gauge-python/releases/download/v0.5.1/"
    "gauge-python-0.5.1.zip"
)
BODY = b"synthetic release archive"
DIGEST = hashlib.sha256(BODY).hexdigest()


def expired_redirect() -> HTTPError:
    return HTTPError(
        "https://release-assets.githubusercontent.com/asset?jwt=private-token",
        618,
        "jwt:expired (synthetic private-token)",
        Message(),
        BytesIO(),
    )


class GaugeDownloadTests(unittest.TestCase):
    def setUp(self) -> None:
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.destination = Path(work.name) / "gauge-python.zip"

    def test_plugin_archive_and_consumer_pin_agree(self) -> None:
        lock = Path(__file__).resolve().parents[1] / "requirements-gauge-runner.txt"
        (getgauge,) = (
            line.split()
            for line in lock.read_text(encoding="utf-8").splitlines()
            if line.startswith("getgauge==")
        )
        self.assertEqual(getgauge[0], f"getgauge=={PLUGIN_VERSION}")
        self.assertIn(f"--hash=sha256:{GETGAUGE_SHA256}", getgauge[1:])
        self.assertEqual(VERSIONS["getgauge"], PLUGIN_VERSION)
        self.assertTrue(
            urlsplit(GETGAUGE_URL).path.endswith(f"/getgauge-{PLUGIN_VERSION}.tar.gz")
        )

    def test_expired_redirects_request_fresh_release_urls(self) -> None:
        errors = [expired_redirect(), expired_redirect()]
        with patch(
            "setup_gauge.urlopen", side_effect=[*errors, BytesIO(BODY)]
        ) as open_url:
            download(RELEASE, DIGEST, self.destination)

        urls = [call.args[0] for call in open_url.call_args_list]
        self.assertEqual(open_url.call_count, 3)
        self.assertEqual(urls[0], RELEASE)
        self.assertEqual(len(set(urls)), 3)
        for url in urls[1:]:
            self.assertEqual(urlsplit(url)._replace(query="").geturl(), RELEASE)
            self.assertTrue(urlsplit(url).query)
        self.assertTrue(all(error.fp.closed for error in errors))
        self.assertEqual(self.destination.read_bytes(), BODY)

    def test_repeated_expiration_fails_without_exposing_the_signed_url(self) -> None:
        errors = [expired_redirect() for _ in range(3)]
        with (
            patch("setup_gauge.urlopen", side_effect=errors) as open_url,
            self.assertRaisesRegex(
                RuntimeError, r"gauge-python\.zip.*HTTP 618"
            ) as caught,
        ):
            download(RELEASE, DIGEST, self.destination)

        self.assertEqual(open_url.call_count, 3)
        self.assertNotIn("private-token", "".join(format_exception(caught.exception)))
        self.assertTrue(all(error.fp.closed for error in errors))
        self.assertFalse(self.destination.exists())

    def test_other_http_errors_fail_without_retry(self) -> None:
        for url, code in ((RELEASE, 404), ("https://files.pythonhosted.org/a", 618)):
            with (
                self.subTest(url=url, code=code),
                patch(
                    "setup_gauge.urlopen",
                    side_effect=HTTPError(url, code, "failure", Message(), BytesIO()),
                ) as open_url,
                self.assertRaisesRegex(RuntimeError, f"HTTP {code}"),
            ):
                download(url, DIGEST, self.destination)
            open_url.assert_called_once()
            self.assertFalse(self.destination.exists())

    def test_replacement_download_still_requires_the_pinned_checksum(self) -> None:
        with (
            patch(
                "setup_gauge.urlopen",
                side_effect=[expired_redirect(), BytesIO(b"unexpected archive")],
            ),
            self.assertRaisesRegex(ValueError, "Unexpected size or checksum"),
        ):
            download(RELEASE, DIGEST, self.destination)
        self.assertFalse(self.destination.exists())
