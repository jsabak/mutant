"""Verify an installed wheel with the separately authored inventory project."""

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    ("Stock count", "behavior.http.json.replace"): "DETECTED",
    ("Stock status", "behavior.http.json.replace"): "SURVIVED",
    ("Reorder level", "behavior.http.json.replace"): "DETECTED",
    ("Stock count", "gauge.step.remove"): "SURVIVED",
    ("Stock count", "gauge.arg.replace"): "DETECTED",
    ("Stock helper", "python.pw.action.remove"): "SURVIVED",
    ("Stock helper", "python.pw.assert.invert"): "DETECTED",
}


def files(source: Path) -> dict[str, str]:
    return {
        member.relative_to(source).as_posix(): hashlib.sha256(
            member.read_bytes()
        ).hexdigest()
        for member in sorted(source.rglob("*"))
        if member.is_file()
    }


def check(python: Path, work: Path, artifacts: Path, browser_libs: Path | None) -> None:
    python, work, artifacts = python.absolute(), work.resolve(), artifacts.resolve()
    if work.is_relative_to(ROOT) or python.is_relative_to(ROOT):
        raise ValueError(
            "The installed interpreter and consumer work must be outside the repository"
        )
    work.mkdir()
    artifacts.mkdir()
    consumer = work / "inventory"
    shutil.copytree(
        ROOT / "examples/inventory",
        consumer,
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    before = files(consumer)
    runner_option = (
        ["--browser-libs", str(browser_libs.resolve())] if browser_libs else []
    )

    def invoke(command: str, *args: str, expected: int = 0) -> None:
        result = subprocess.run(
            [str(python), "-I", "-m", "mutant.cli", command, *args],
            cwd=work,
            capture_output=True,
            check=False,
            timeout=420,
        )
        (artifacts / f"{command}-{len(list(artifacts.iterdir()))}.txt").write_bytes(
            result.stdout + result.stderr
        )
        if result.returncode != expected:
            raise RuntimeError(
                f"{command} returned {result.returncode} instead of {expected}"
            )

    base = ("--project", str(consumer))
    plan = work / "plan.json"
    output = work / "campaign"
    invoke("doctor", *base, *runner_option)
    invoke("plan", *base, "--output", str(plan))
    execution = (*base, "--plan-file", str(plan), *runner_option)
    invoke("run", *execution, "--output-dir", str(output))
    report_bytes = (output / "report.json").read_bytes()
    (artifacts / "report.json").write_bytes(report_bytes)
    shutil.copyfile(output / "report.html", artifacts / "report.html")
    shutil.copyfile(plan, artifacts / "plan.json")
    shutil.copyfile(output / "evidence.jsonl", artifacts / "evidence.jsonl")
    report = json.loads(report_bytes)
    actual = {
        (entry["scenario"], entry["operator"]): entry["verdict"]["disposition"]
        for entry in report["entries"]
    }
    if len(report["entries"]) != len(EXPECTED) or actual != EXPECTED:
        raise RuntimeError(f"Native wheel consumer verdicts disagree: {actual}")
    expected_rates = {"behavior": 2 / 3, "spec": 0.5, "test_code": 0.5}
    if {
        family: metrics["detection_rate"]
        for family, metrics in report["families"].items()
    } != expected_rates:
        raise RuntimeError("The native wheel consumer metrics disagree")
    selected = next(
        entry for entry in report["entries"] if entry["scenario"] == "Reorder level"
    )
    replay = work / "replay"
    invoke(
        "replay", *execution, "--mutant", selected["id"], "--output-dir", str(replay)
    )
    replayed = json.loads((replay / "report.json").read_bytes())
    if replayed["fingerprint"] != report["fingerprint"] or replayed["entries"] != [
        selected
    ]:
        raise RuntimeError("Replay did not reproduce the selected semantic result")
    shutil.copyfile(replay / "report.json", artifacts / "replay.json")
    regenerated = work / "imported.html"
    invoke(
        "report", "--input", str(output / "report.json"), "--output", str(regenerated)
    )
    if regenerated.read_bytes() != (output / "report.html").read_bytes():
        raise RuntimeError("Regenerated HTML differs from native HTML")
    if files(consumer) != before:
        raise RuntimeError("The wheel consumer project changed during execution")
    fixture = consumer / "application/inventory.json"
    original = fixture.read_bytes()
    stale = work / "stale"
    try:
        fixture.write_bytes(original + b"\n")
        invoke(
            "replay",
            *execution,
            "--mutant",
            selected["id"],
            "--output-dir",
            str(stale),
            expected=2,
        )
        if stale.exists():
            raise RuntimeError("A stale plan reached native execution")
    finally:
        fixture.write_bytes(original)
    if files(consumer) != before:
        raise RuntimeError("The replay test left the consumer fixture changed")
    extension_script = work / "run_inventory_extension.py"
    shutil.copyfile(ROOT / "examples/run_inventory_extension.py", extension_script)
    extension_output = work / "extension"
    extension = subprocess.run(
        [
            str(python),
            "-I",
            str(extension_script),
            *base,
            "--output",
            str(extension_output),
            *runner_option,
        ],
        cwd=work,
        capture_output=True,
        check=False,
        timeout=100,
    )
    (artifacts / "extension.txt").write_bytes(extension.stdout + extension.stderr)
    if extension.returncode:
        raise RuntimeError("The native extension example did not complete")
    extension_report = (extension_output / "report.json").read_bytes()
    (artifacts / "extension.json").write_bytes(extension_report)
    (entry,) = json.loads(extension_report)["entries"]
    if (entry["operator"], entry["verdict"]["disposition"]) != (
        "inventory.increment",
        "DETECTED",
    ):
        raise RuntimeError("The native extension did not detect the new argument")

    template = (consumer / "campaign.toml").read_text(encoding="utf-8")
    limited_config = consumer / "limited.toml"
    try:
        limited_config.write_bytes(
            template.replace("max_mutants = 7", "max_mutants = 1").encode("utf-8")
        )
        limited_plan = work / "limited-plan.json"
        limited_out = work / "limited"
        limited_flags = (*base, "--config", limited_config.name)
        invoke("plan", *limited_flags, "--output", str(limited_plan))
        invoke(
            "run",
            *limited_flags,
            "--plan-file",
            str(limited_plan),
            "--output-dir",
            str(limited_out),
            *runner_option,
            expected=3,
        )
        limited_report = (limited_out / "report.json").read_bytes()
        (artifacts / "limited.json").write_bytes(limited_report)
        limited = json.loads(limited_report)
        if (
            limited["stop"] != "MUTANT_LIMIT"
            or sum(row["verdict"] is None for row in limited["entries"]) != 6
        ):
            raise RuntimeError("The actual campaign limit lost pending entries")
    finally:
        limited_config.unlink(missing_ok=True)
    if files(consumer) != before:
        raise RuntimeError("Consumer verification left modified input files")
    print(
        f"Verified {len(EXPECTED)} native verdicts, replay, stale-plan rejection, HTML, extension and limit"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--browser-libs", type=Path)
    flags = parser.parse_args()
    check(flags.python, flags.work, flags.artifacts, flags.browser_libs)
