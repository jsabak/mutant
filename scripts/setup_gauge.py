"""Provision hash-verified Gauge assets for the hosted consumer check."""

import argparse
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen
from uuid import uuid4
from zipfile import ZipFile

GAUGE_VERSION = "1.6.35"
BINARIES = {
    "Linux": (
        "linux",
        "gauge",
        "6d23292d876f884b43479ff0e50de85132d55579b1f89e2711047cc702d8ed88",
    ),
    "Windows": (
        "windows",
        "gauge.exe",
        "dc5d7c76c23a3e4412d769617f3fe1247828bbbca0c66643cb31a41f8ab7bd29",
    ),
}


class RejectMetadataRedirects(HTTPRedirectHandler):
    def redirect_request(
        self, req: Request, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


def release_metadata(request: Request) -> dict[str, Any]:
    limit = 1024 * 1024
    opener = build_opener(RejectMetadataRedirects())
    try:
        with opener.open(request, timeout=30) as response:
            body = response.read(limit + 1)
    except HTTPError as error:
        host = urlsplit(request.full_url).hostname
        rate_limited = error.code == 429 or (
            error.code == 403
            and (
                error.headers.get("X-RateLimit-Remaining") == "0"
                or "Retry-After" in error.headers
            )
        )
        error.close()
        detail = " (API rate limit)" if rate_limited else ""
        raise RuntimeError(
            f"Release metadata request to {host} failed: HTTP {error.code}{detail}"
        ) from None
    if len(body) > limit:
        raise ValueError("Unexpected release metadata size")
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError("Unexpected release metadata format")
    return data


def getgauge_download(version: str, hashes: frozenset[str]) -> tuple[str, str, str]:
    filename = f"getgauge-{version}.tar.gz"
    release = release_metadata(
        Request(f"https://pypi.org/pypi/getgauge/{version}/json")
    )
    for asset in release["urls"]:
        if (
            asset.get("filename") == filename
            and asset.get("packagetype") == "sdist"
            and asset.get("yanked") is False
            and asset["digests"]["sha256"] in hashes
        ):
            url = asset["url"]
            parts = urlsplit(url)
            if (
                parts.scheme == "https"
                and parts.netloc == "files.pythonhosted.org"
                and parts.path.startswith("/packages/")
                and parts.path.endswith(f"/{filename}")
                and not (parts.query or parts.fragment)
            ):
                return filename, url, asset["digests"]["sha256"]
    raise ValueError(f"No GetGauge {version} source archive matches the lock")


def plugin_download(
    version: str, *, github_token: str | None = None
) -> tuple[str, str, str]:
    tag = f"v{version}"
    filename = f"gauge-python-{version}.zip"
    url = f"https://github.com/getgauge/gauge-python/releases/download/{tag}/{filename}"
    request = Request(
        f"https://api.github.com/repos/getgauge/gauge-python/releases/tags/{tag}"
    )
    if github_token:
        request.add_unredirected_header("Authorization", f"Bearer {github_token}")
    release = release_metadata(request)
    if (
        release["tag_name"] == tag
        and release["draft"] is False
        and release["prerelease"] is False
    ):
        for asset in release["assets"]:
            digest = asset.get("digest")
            if (
                asset.get("name") == filename
                and asset.get("browser_download_url") == url
                and asset.get("state") == "uploaded"
                and isinstance(digest, str)
                and re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
            ):
                return filename, url, digest.removeprefix("sha256:")
    raise ValueError(f"No published SHA-256 digest for Gauge Python {version}")


def download(url: str, expected: str, destination: Path) -> None:
    limit = 64 * 1024 * 1024
    request_url = url
    for attempt in range(3):
        try:
            with urlopen(request_url, timeout=30) as response:  # nosec B310 - fixed HTTPS asset
                data = response.read(limit + 1)
            break
        except HTTPError as error:
            error.close()
            if (
                error.code != 618
                or not url.startswith("https://github.com/")
                or attempt == 2
            ):
                raise RuntimeError(
                    f"Download failed for {destination.name}: HTTP {error.code}"
                ) from None
            # Request a fresh redirect from GitHub after an expired signed asset URL.
            request_url = f"{url}?mutant_retry={uuid4().hex}"
    if len(data) > limit or hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected size or checksum for {destination.name}")
    with destination.open("xb") as output:
        output.write(data)


def setup(stage: Path) -> None:
    from mutant.gauge_runner import GETGAUGE_HASHES, GETGAUGE_VERSION

    if platform.machine().lower() not in {"amd64", "x86_64"}:
        raise ValueError("The hosted consumer check expects an x64 runner")
    asset, executable, checksum = BINARIES[platform.system()]
    plugin_zip, plugin_url, plugin_hash = plugin_download(
        GETGAUGE_VERSION, github_token=os.environ.pop("MUTANT_GITHUB_TOKEN", None)
    )
    sdist, sdist_url, sdist_hash = getgauge_download(GETGAUGE_VERSION, GETGAUGE_HASHES)
    stage = stage.absolute()
    stage.mkdir()
    binary_dir = stage / "bin"
    binary_dir.mkdir()
    gauge_home = stage / "gauge-home"
    gauge_config = gauge_home / "config"
    gauge_config.mkdir(parents=True)
    (gauge_config / "gauge.properties").write_text(
        "check_updates = false\n", encoding="utf-8"
    )
    gauge_zip = f"gauge-{GAUGE_VERSION}-{asset}.x86_64.zip"
    gauge_asset = stage / gauge_zip
    download(
        f"https://github.com/getgauge/gauge/releases/download/v{GAUGE_VERSION}/{gauge_zip}",
        checksum,
        gauge_asset,
    )
    gauge = binary_dir / executable
    with ZipFile(gauge_asset) as archive:
        (member,) = [
            item for item in archive.namelist() if Path(item).name == executable
        ]
        gauge.write_bytes(archive.read(member))
    gauge.chmod(0o755)
    plugin = stage / plugin_zip
    download(plugin_url, plugin_hash, plugin)
    download(sdist_url, sdist_hash, stage / sdist)
    print(
        f"Verified Gauge Python {GETGAUGE_VERSION} archive SHA-256 {plugin_hash}",
        flush=True,
    )
    env = {
        **os.environ,
        "GAUGE_HOME": str(gauge_home),
        "GAUGE_TELEMETRY_ENABLED": "false",
    }
    subprocess.run(
        [str(gauge), "install", "python", "--file", str(plugin)],
        env=env,
        check=True,
        timeout=60,
    )
    subprocess.run([str(gauge), "--version"], env=env, check=True, timeout=15)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    setup(parser.parse_args().stage)
