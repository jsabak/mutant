"""Verify the five operator changes through the installed MUTANT CLI."""

import argparse
import json
import shutil
import subprocess
from collections import Counter
from pathlib import Path

from check_consumer import ROOT, files

PREFERENCE_SCENARIO = "Preferences and status"
PREFERENCE_MATCHERS = {
    "to_have_value",
    "to_be_enabled",
    "to_be_disabled",
    "not_to_be_checked",
    "to_contain_text",
    "to_have_attribute",
    "to_have_accessible_name",
}
EXPECTED = Counter(
    {
        ("Visibility and count", "python.pw.assert.invert", "DETECTED"): 2,
        (PREFERENCE_SCENARIO, "python.pw.assert.invert", "DETECTED"): 7,
        ("Stock label", "python.pw.assert.locator.replace", "DETECTED"): 1,
        ("Delivery request", "gauge.arg.replace", "DETECTED"): 1,
        ("Product count", "behavior.http.json.swap", "SURVIVED"): 1,
        ("Product order", "behavior.http.json.swap", "DETECTED"): 1,
        ("Approval status", "behavior.http.json.replace", "DETECTED"): 1,
        ("Download availability", "behavior.http.json.replace", "DETECTED"): 1,
    }
)


def check(python: Path, work: Path, artifacts: Path, browser_libs: Path | None) -> None:
    python, work, artifacts = python.absolute(), work.resolve(), artifacts.resolve()
    if work.is_relative_to(ROOT) or python.is_relative_to(ROOT):
        raise ValueError(
            "The installed interpreter and consumer work must be outside the repository"
        )
    work.mkdir()
    artifacts.mkdir()
    project = work / "operators"
    shutil.copytree(
        ROOT / "examples/operators",
        project,
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    before = files(project)
    base = ("--project", str(project), "--config", "discovery.toml")
    plan = artifacts / "plan.json"
    execution: tuple[str, ...] = (*base, "--plan-file", str(plan))
    if browser_libs is not None:
        execution += ("--browser-libs", str(browser_libs.resolve()))

    def invoke(label: str, *args: str) -> None:
        result = subprocess.run(
            [str(python), "-I", "-m", "mutant.cli", *args],
            cwd=work,
            capture_output=True,
            check=False,
            timeout=420,
        )
        (artifacts / f"{label}.txt").write_bytes(result.stdout + result.stderr)
        if result.returncode:
            raise RuntimeError(f"{label} returned {result.returncode}")

    invoke("plan", "plan", "--discover", *base, "--output", str(plan))
    planned = json.loads(plan.read_bytes())["experiments"]
    preference_trials = [
        row for row in planned if row["scenario"] == PREFERENCE_SCENARIO
    ]
    member = "step_impl/preferences.py"
    source_lines = (project / member).read_text(encoding="utf-8").splitlines()
    if (
        len(preference_trials) != len(PREFERENCE_MATCHERS)
        or {
            source_lines[row["line"] - 1].split(")).", 1)[1].split("(", 1)[0]
            for row in preference_trials
            if row.get("member") == member and row.get("scope") == "check_preferences"
        }
        != PREFERENCE_MATCHERS
    ):
        raise RuntimeError(
            "Discovery did not select each supported preference assertion"
        )
    run = artifacts / "run"
    invoke("run", "run", *execution, "--output-dir", str(run))
    report = json.loads((run / "report.json").read_bytes())
    entries = report["entries"]
    actual = Counter(
        (row["scenario"], row["operator"], row["verdict"]["disposition"])
        for row in entries
    )
    if report["status"] != "COMPLETE" or actual != EXPECTED:
        raise RuntimeError(f"Native operator verdicts disagree: {actual}")
    records = [
        json.loads(row) for row in (run / "evidence.jsonl").read_bytes().splitlines()
    ]
    for entry in entries:
        controls = [
            row
            for row in records
            if row["experiment_id"] == entry["id"] and row["side"] == "control"
        ]
        variants = [
            row
            for row in records
            if row["experiment_id"] == entry["id"] and row["side"] == "variant"
        ]
        if (
            len(controls) != 2
            or any(row["outcome"] != "PASS" for row in controls)
            or len(variants) != 1
            or variants[0]["activation"] != "ACTIVATED"
        ):
            raise RuntimeError("Native operator evidence is incomplete")
        if entry["scenario"] == PREFERENCE_SCENARIO and (
            variants[0]["attribution"] != "TARGET_ASSERTION"
            or variants[0]["browser"]["apply"]
        ):
            raise RuntimeError(
                "The inverted assertion did not fail at the selected site"
            )
    replay_cases = [
        next(
            row
            for row in entries
            if row["operator"] == operator
            and row["scenario"] != PREFERENCE_SCENARIO
            and row["verdict"]["disposition"] == "DETECTED"
        )
        for operator in sorted({row["operator"] for row in entries})
    ]
    replay_cases.extend(
        row for row in entries if row["scenario"] == PREFERENCE_SCENARIO
    )
    for index, entry in enumerate(replay_cases, 1):
        replay = artifacts / f"replay-{index}"
        invoke(
            f"replay-{index}",
            "replay",
            *execution,
            "--mutant",
            entry["id"],
            "--output-dir",
            str(replay),
        )
        replayed = json.loads((replay / "report.json").read_bytes())
        if replayed["status"] != "COMPLETE" or replayed["entries"] != [entry]:
            raise RuntimeError(
                f"Replay disagrees for {entry['operator']} ({entry['id']})"
            )
    for label, member, original, changed, scenario, expected in (
        (
            "preexisting-display",
            "application/index.html",
            '<span id="status"></span>',
            '<span id="status">  pending  </span>',
            "Approval status",
            "INCONCLUSIVE",
        ),
        (
            "missing-locator",
            "discovery.toml",
            'values = ["#reorder"]',
            'values = ["#missing"]',
            "Stock label",
            "BASELINE_FAILED",
        ),
    ):
        negative = work / label
        shutil.copytree(project, negative)
        selected = negative / member
        source = selected.read_text(encoding="utf-8")
        if source.count(original) != 1:
            raise RuntimeError(f"The {label} fixture input changed")
        selected.write_text(source.replace(original, changed, 1), encoding="utf-8")
        base = ("--project", str(negative), "--config", "discovery.toml")
        plan = artifacts / f"{label}-plan.json"
        invoke(f"{label}-plan", "plan", "--discover", *base, "--output", str(plan))
        planned = json.loads(plan.read_bytes())["experiments"]
        trial = next(row for row in planned if row["scenario"] == scenario)
        output = artifacts / label
        libs = ("--browser-libs", str(browser_libs.resolve())) if browser_libs else ()
        invoke(
            label,
            "replay",
            *base,
            "--plan-file",
            str(plan),
            "--mutant",
            trial["id"],
            "--output-dir",
            str(output),
            *libs,
        )
        negative_report = json.loads((output / "report.json").read_bytes())
        (entry,) = negative_report["entries"]
        if entry["verdict"]["disposition"] != expected:
            raise RuntimeError(
                f"The {label} counterexample returned {entry['verdict']}"
            )
    if files(project) != before:
        raise RuntimeError("The original consumer files changed")
    print(
        "Verified 15 native verdicts, 12 replays, two negative cases, and intact consumer files"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--browser-libs", type=Path)
    args = parser.parse_args()
    check(args.python, args.work, args.artifacts, args.browser_libs)
