"""Build and verify the wheel and source archive from an explicit source set."""

import argparse
import gzip
import os
import shutil
import tarfile
import tempfile
import tomllib
import zipfile
from email.parser import BytesParser
from importlib import import_module
from pathlib import Path
from typing import Protocol, cast

ROOT = Path(__file__).resolve().parents[1]
SOURCE_FILES = {
    "pyproject.toml",
    "README.md",
    "MANIFEST.in",
    "LICENSE",
    "NOTICE",
    "assets/branding/README.md",
    "assets/branding/mutant-logo.png",
    "assets/branding/mutant-logo-white.png",
}


class BuildBackend(Protocol):
    def build_sdist(self, sdist_directory: str) -> str: ...
    def build_wheel(self, wheel_directory: str) -> str: ...


def stamp_source(source: Path, epoch: int) -> None:
    """Use deterministic tar headers and a gzip timestamp for release builds."""
    normalized = source.with_suffix(".canonical")
    with (
        tarfile.open(source, "r:gz") as archive,
        normalized.open("xb") as output,
        gzip.GzipFile(filename="", mode="wb", fileobj=output, mtime=epoch) as encoded,
        tarfile.open(fileobj=encoded, mode="w") as rebuilt,
    ):
        for member in sorted(archive.getmembers(), key=lambda item: item.name):
            entry = tarfile.TarInfo(member.name)
            entry.mtime = epoch
            if member.isdir():
                entry.type = tarfile.DIRTYPE
                entry.mode = 0o755
                rebuilt.addfile(entry)
            else:
                body = archive.extractfile(member)
                if not member.isfile() or body is None:
                    raise ValueError("The source archive contains a nonportable member")
                with body:
                    entry.size = member.size
                    entry.mode = 0o644
                    rebuilt.addfile(entry, body)
    normalized.replace(source)


def check_metadata(raw: bytes, name: str, version: str) -> None:
    metadata = BytesParser().parsebytes(raw)
    if (
        metadata["Name"] != name
        or metadata["Version"] != version
        or metadata["License-Expression"] != "Apache-2.0"
        or set(metadata.get_all("License-File", [])) != {"LICENSE", "NOTICE"}
    ):
        raise RuntimeError("The package metadata does not match the release")


def build(output: Path) -> None:
    build_meta = cast(BuildBackend, import_module("setuptools.build_meta"))
    output = output.absolute()
    output.mkdir()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    name, version = project["name"], project["version"]
    needed = {file.relative_to(ROOT).as_posix() for file in ROOT.glob("mutant/*.py")}
    runner_lock = "mutant/requirements-gauge-runner.txt"
    needed.update({"mutant/report-v1.schema.json", runner_lock})
    sources = needed | SOURCE_FILES
    with tempfile.TemporaryDirectory(prefix="mutant-build-", dir=output) as temp:
        staged = Path(temp)
        for path in sorted(sources):
            target = staged / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, target)
        cwd = Path.cwd()
        try:
            os.chdir(staged)
            source = output / build_meta.build_sdist(str(output))
            wheel = output / build_meta.build_wheel(str(output))
        finally:
            os.chdir(cwd)

    stem = f"{name}-{version}"
    metadata = f"{stem}.dist-info"
    wheel_info = {
        f"{metadata}/{filename}"
        for filename in (
            "METADATA",
            "WHEEL",
            "entry_points.txt",
            "top_level.txt",
            "RECORD",
            "licenses/LICENSE",
            "licenses/NOTICE",
        )
    }
    with zipfile.ZipFile(wheel) as archive:
        if sorted(archive.namelist()) != sorted(needed | wheel_info):
            raise RuntimeError("The wheel contains an unexpected set of files")
        if archive.read(runner_lock) != (ROOT / runner_lock).read_bytes():
            raise RuntimeError("The wheel lock file differs from the source")
        for filename in ("LICENSE", "NOTICE"):
            if (
                archive.read(f"{metadata}/licenses/{filename}")
                != (ROOT / filename).read_bytes()
            ):
                raise RuntimeError("The wheel license files differ from the source")
        check_metadata(archive.read(f"{metadata}/METADATA"), name, version)

    source_info = {"PKG-INFO", "setup.cfg"} | {
        f"{name}.egg-info/{filename}"
        for filename in (
            "PKG-INFO",
            "SOURCES.txt",
            "dependency_links.txt",
            "entry_points.txt",
            "top_level.txt",
        )
    }
    with tarfile.open(source) as archive:
        members = archive.getmembers()
        names = [entry.name for entry in members if entry.isfile()]
        if sorted(names) != sorted(
            f"{stem}/{path}" for path in sources | source_info
        ) or any(not (entry.isfile() or entry.isdir()) for entry in members):
            raise RuntimeError("The source archive contains an unexpected set of files")
        for path in sorted(sources):
            stream = archive.extractfile(f"{stem}/{path}")
            if stream is None or stream.read() != (ROOT / path).read_bytes():
                raise RuntimeError(f"The source archive changed {path}")
        pkg_info = archive.extractfile(f"{stem}/PKG-INFO")
        if pkg_info is None:
            raise RuntimeError("The source archive is missing its metadata")
        check_metadata(pkg_info.read(), name, version)
    if "SOURCE_DATE_EPOCH" in os.environ:
        stamp_source(source, int(os.environ["SOURCE_DATE_EPOCH"]))
    print(wheel)
    print(source)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
