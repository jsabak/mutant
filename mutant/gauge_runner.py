"""Read the same GetGauge pin in source checkouts and installed packages."""

import re
from importlib.resources import files


def parse_runner_pin(text: str) -> tuple[str, frozenset[str]]:
    if any(line.endswith("\\") and "#" in line for line in text.splitlines()):
        raise ValueError(
            "Comments cannot continue onto another line in the Gauge runner lock"
        )
    lines = [
        content
        for line in text.replace("\\\r\n", "").replace("\\\n", "").splitlines()
        if (content := re.sub(r"(^|\s+)#.*", "", line).strip())
    ]
    if len(lines) == 1:
        requirement, *hashes = lines[0].split()
        version = re.fullmatch(r"getgauge==([0-9]+\.[0-9]+\.[0-9]+)", requirement)
        if (
            version
            and hashes
            and all(
                re.fullmatch(r"--hash=sha256:[0-9a-f]{64}", digest) for digest in hashes
            )
        ):
            return version[1], frozenset(
                digest.removeprefix("--hash=sha256:") for digest in hashes
            )
    raise ValueError(
        "The Gauge runner lock must contain one exact GetGauge version and SHA-256 hashes"
    )


GETGAUGE_VERSION, GETGAUGE_HASHES = parse_runner_pin(
    files("mutant")
    .joinpath("requirements-gauge-runner.txt")
    .read_text(encoding="utf-8")
)
