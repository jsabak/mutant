"""Regression tests for GitHub release asset downloads."""

import hashlib
import subprocess
import sys
import tempfile
import unittest
from email.message import Message
from io import BytesIO
from pathlib import Path
from traceback import format_exception
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.response import addinfourl
from zipfile import ZipFile

from setup_gauge import (
    download,
    getgauge_download,
    plugin_download,
    setup,
)

from mutant.gauge_runner import GETGAUGE_VERSION, parse_runner_pin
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
        self.assertEqual(
            lock.read_text(encoding="utf-8").strip(),
            "-r mutant/requirements-gauge-runner.txt",
        )
        self.assertEqual(VERSIONS["getgauge"], GETGAUGE_VERSION)

    def test_consumer_runtime_follows_a_new_pin(self) -> None:
        version = subprocess.check_output(
            [
                sys.executable,
                "-c",
                "from mutant import gauge_runner\n"
                'gauge_runner.GETGAUGE_VERSION = "0.5.42"\n'
                "from mutant.project import VERSIONS\n"
                'print(VERSIONS["getgauge"])',
            ],
            cwd=Path(__file__).resolve().parents[1],
            text=True,
            timeout=15,
        )
        self.assertEqual(version.strip(), "0.5.42")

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


class GaugeReleaseTests(unittest.TestCase):
    sdist_digest = "a" * 64
    plugin_digest = "b" * 64
    version = "0.5.42"
    sdist = f"getgauge-{version}.tar.gz"
    plugin = f"gauge-python-{version}.zip"
    sdist_url = f"https://files.pythonhosted.org/packages/synthetic/{sdist}"
    plugin_url = f"https://github.com/getgauge/gauge-python/releases/download/v{version}/{plugin}"

    def sdist_metadata(self) -> dict:
        return {
            "urls": [
                {
                    "filename": self.sdist,
                    "packagetype": "sdist",
                    "yanked": False,
                    "digests": {"sha256": self.sdist_digest},
                    "url": self.sdist_url,
                }
            ]
        }

    def plugin_metadata(self) -> dict:
        return {
            "tag_name": f"v{self.version}",
            "draft": False,
            "prerelease": False,
            "assets": [
                {
                    "name": self.plugin,
                    "browser_download_url": self.plugin_url,
                    "state": "uploaded",
                    "digest": f"sha256:{self.plugin_digest}",
                }
            ],
        }

    def test_setup_follows_a_new_pin_for_both_artifacts(self) -> None:
        version, hashes = parse_runner_pin(
            f"getgauge=={self.version} \\\n    --hash=sha256:{self.sdist_digest}\n"
        )

        def fake_download(url: str, expected: str, destination: Path) -> None:
            if destination.name.startswith("gauge-1.6.35"):
                with ZipFile(destination, "w") as archive:
                    archive.writestr("gauge", "synthetic binary")

        with (
            tempfile.TemporaryDirectory() as work,
            patch("setup_gauge.platform.machine", return_value="x86_64"),
            patch("setup_gauge.platform.system", return_value="Linux"),
            patch("mutant.gauge_runner.GETGAUGE_VERSION", version),
            patch("mutant.gauge_runner.GETGAUGE_HASHES", hashes),
            patch.dict("os.environ", {"MUTANT_GITHUB_TOKEN": "synthetic-job-token"}),
            patch(
                "setup_gauge.release_metadata",
                side_effect=[self.plugin_metadata(), self.sdist_metadata()],
            ) as metadata,
            patch("setup_gauge.download", side_effect=fake_download) as fetch,
            patch("setup_gauge.subprocess.run") as run,
        ):
            stage = Path(work) / "stage"
            setup(stage)

        plugin_request, pypi_request = [
            call.args[0] for call in metadata.call_args_list
        ]
        self.assertEqual(
            [plugin_request.full_url, pypi_request.full_url],
            [
                f"https://api.github.com/repos/getgauge/gauge-python/releases/tags/v{version}",
                f"https://pypi.org/pypi/getgauge/{version}/json",
            ],
        )
        self.assertEqual(
            plugin_request.get_header("Authorization"), "Bearer synthetic-job-token"
        )
        self.assertNotIn("Authorization", plugin_request.headers)
        self.assertIsNone(pypi_request.get_header("Authorization"))
        self.assertEqual(
            [call.args for call in fetch.call_args_list][1:],
            [
                (self.plugin_url, self.plugin_digest, stage / self.plugin),
                (self.sdist_url, self.sdist_digest, stage / self.sdist),
            ],
        )
        self.assertEqual(run.call_args_list[0].args[0][-1], str(stage / self.plugin))
        for call in run.call_args_list:
            self.assertNotIn("MUTANT_GITHUB_TOKEN", call.kwargs["env"])

    def test_sdist_requires_a_locked_digest_and_the_pypi_file_host(self) -> None:
        wrong_host = self.sdist_metadata()
        wrong_host["urls"][0]["url"] = self.sdist_url.replace(
            "files.pythonhosted.org", "example.invalid"
        )
        for metadata, hashes in (
            (self.sdist_metadata(), frozenset({"c" * 64})),
            (wrong_host, frozenset({self.sdist_digest})),
        ):
            with (
                self.subTest(metadata=metadata),
                patch("setup_gauge.release_metadata", return_value=metadata),
                self.assertRaisesRegex(ValueError, "source archive matches the lock"),
            ):
                getgauge_download(self.version, hashes)

    def test_plugin_requires_a_digest_for_the_exact_published_asset(self) -> None:
        wrong_url = self.plugin_metadata()
        wrong_url["assets"][0]["browser_download_url"] = (
            "https://example.invalid/plugin"
        )
        missing_digest = self.plugin_metadata()
        del missing_digest["assets"][0]["digest"]
        draft = self.plugin_metadata()
        draft["draft"] = True
        invalid_state = self.plugin_metadata()
        invalid_state["prerelease"] = None
        for metadata in (wrong_url, missing_digest, draft, invalid_state):
            with (
                self.subTest(metadata=metadata),
                patch("setup_gauge.release_metadata", return_value=metadata),
                self.assertRaisesRegex(ValueError, "No published SHA-256 digest"),
            ):
                plugin_download(self.version)

    def test_pin_requires_one_exact_version_with_hashes(self) -> None:
        pin = f"getgauge=={self.version} --hash=sha256:{self.sdist_digest}"
        for text in (
            "",
            "getgauge>=0.5.3",
            f"{pin}\n{pin}",
            f"{pin}\n-r other.txt",
            f"# Comment \\\n--pre\n{pin}",
            f"{pin}#undelimited-comment",
            f"getgauge=={self.version}\\\n--hash=sha256:{self.sdist_digest}",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_runner_pin(text)

    def test_metadata_rejects_redirects_before_the_next_request(self) -> None:
        class RedirectResponse(addinfourl):
            msg = "Found"

        url = f"https://api.github.com/repos/getgauge/gauge-python/releases/tags/v{self.version}"
        headers = Message()
        headers["Location"] = "https://example.invalid/metadata?token=synthetic-secret"
        response = RedirectResponse(BytesIO(), headers, url, 302)
        with (
            patch(
                "urllib.request.HTTPSHandler.https_open", return_value=response
            ) as fetch,
            self.assertRaisesRegex(
                RuntimeError, r"api\.github\.com.*HTTP 302"
            ) as caught,
        ):
            plugin_download(self.version, github_token="synthetic-job-token")
        fetch.assert_called_once()
        self.assertTrue(response.closed)
        self.assertNotIn(
            "synthetic-secret", "".join(format_exception(caught.exception))
        )

    def test_metadata_distinguishes_rate_limits_from_other_forbidden_responses(
        self,
    ) -> None:
        url = f"https://api.github.com/repos/getgauge/gauge-python/releases/tags/v{self.version}"
        for remaining, expected in (
            ("0", r"api\.github\.com.*HTTP 403.*rate limit"),
            ("5", r"api\.github\.com.*HTTP 403$"),
        ):
            headers = Message()
            headers["X-RateLimit-Remaining"] = remaining
            error = HTTPError(url, 403, "Forbidden", headers, BytesIO())
            with (
                self.subTest(remaining=remaining),
                patch(
                    "urllib.request.HTTPSHandler.https_open", side_effect=error
                ) as fetch,
                self.assertRaisesRegex(RuntimeError, expected) as caught,
            ):
                plugin_download(self.version, github_token="synthetic-job-token")
            fetch.assert_called_once()
            self.assertTrue(error.fp.closed)
            self.assertNotIn(
                "synthetic-job-token", "".join(format_exception(caught.exception))
            )
