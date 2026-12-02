"""Provision hash-verified Gauge assets for the hosted consumer check."""

import argparse
import hashlib
import os
import platform
import subprocess
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen
from uuid import uuid4
from zipfile import ZipFile

GAUGE_VERSION = "1.6.35"
PLUGIN_VERSION = "0.5.1"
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
PLUGIN_SHA256 = "231b33905b8e5d2a62ea2b08681ac8ff388cc4870127cdba3b1da24efc70bfbe"
GETGAUGE_SHA256 = "8e6c61ede7986aacd05bd6a871a48e000ea6601189c3128bc2aeabcf2f00c0f7"
GETGAUGE_URL = (
    "https://files.pythonhosted.org/packages/82/30/"
    "791d1c3925348e95c7cfbe97d3ac44f55afa3d77c9310e2a7c15b420eadc/"
    "getgauge-0.5.1.tar.gz"
)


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
    if platform.machine().lower() not in {"amd64", "x86_64"}:
        raise ValueError("The hosted consumer check expects an x64 runner")
    asset, executable, checksum = BINARIES[platform.system()]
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
    plugin_zip = f"gauge-python-{PLUGIN_VERSION}.zip"
    plugin = stage / plugin_zip
    download(
        f"https://github.com/getgauge/gauge-python/releases/download/v{PLUGIN_VERSION}/{plugin_zip}",
        PLUGIN_SHA256,
        plugin,
    )
    download(GETGAUGE_URL, GETGAUGE_SHA256, stage / "getgauge-0.5.1.tar.gz")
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    setup(parser.parse_args().stage)
