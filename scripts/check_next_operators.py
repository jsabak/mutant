"""Verify the additional operators through the installed native CLI."""

import argparse
import json
import shutil
import subprocess
from pathlib import Path

from check_consumer import ROOT, files

EXPECTED = {
    ("Required date", "behavior.http.json.remove", None): "DETECTED",
    ("Heading only", "behavior.http.json.remove", None): "SURVIVED",
    ("Exact slot count", "behavior.http.json.array.remove", None): "DETECTED",
    ("Nonempty slots", "behavior.http.json.array.remove", None): "SURVIVED",
    ("Color filter", "python.pw.input.replace", None): "DETECTED",
    ("Preview currency", "gauge.step.swap_adjacent", None): "DETECTED",
    ("Exact booking status", "python.pw.assert.weaken", False): "DETECTED",
    ("Exact booking status", "python.pw.assert.weaken", True): "SURVIVED",
}


def check(python: Path, work: Path, artifacts: Path, browser_libs: Path | None) -> None:
    python, work, artifacts = python.absolute(), work.resolve(), artifacts.resolve()
    if work.is_relative_to(ROOT) or python.is_relative_to(ROOT):
        raise ValueError(
            "The installed interpreter and consumer work must be outside the repository"
        )
    work.mkdir()
    artifacts.mkdir()
    project = work / "booking"
    shutil.copytree(
        ROOT / "examples/next_operators",
        project,
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    before = files(project)
    libs = ("--browser-libs", str(browser_libs.resolve())) if browser_libs else ()

    def invoke(label: str, *args: str, root: Path = project) -> None:
        result = subprocess.run(
            [
                str(python),
                "-I",
                "-m",
                "mutant.cli",
                *args,
                "--project",
                str(root),
                "--config",
                "discovery.toml",
            ],
            cwd=work,
            capture_output=True,
            check=False,
            timeout=420,
        )
        (artifacts / f"{label}.txt").write_bytes(result.stdout + result.stderr)
        if result.returncode:
            raise RuntimeError(f"{label} returned {result.returncode}")

    plan = artifacts / "plan.json"
    invoke("plan", "plan", "--discover", "--output", str(plan))
    run = artifacts / "run"
    invoke("run", "run", "--plan-file", str(plan), "--output-dir", str(run), *libs)
    report = json.loads((run / "report.json").read_bytes())
    entries = report["entries"]
    actual = {
        (
            row["scenario"],
            row["operator"],
            row.get("comparison", {}).get("weakened"),
        ): row["verdict"]["disposition"]
        for row in entries
    }
    if (
        report["status"] != "COMPLETE"
        or len(entries) != len(EXPECTED)
        or actual != EXPECTED
    ):
        raise RuntimeError(f"Native operator verdicts disagree: {actual}")
    (pair,) = report["comparisons"]
    if (
        pair["outcome"] != "DETECTION_LOST"
        or report["families"]["behavior"]["planned"] != 4
    ):
        raise RuntimeError(f"Unexpected comparison outcome or metrics: {pair}")
    records = [
        json.loads(row) for row in (run / "evidence.jsonl").read_bytes().splitlines()
    ]
    for entry in entries:
        trials = [
            record for record in records if record["experiment_id"] == entry["id"]
        ]
        controls = [record for record in trials if record["side"] == "control"]
        variants = [record for record in trials if record["side"] == "variant"]
        if len(controls) != 2 or any(
            record["outcome"] != "PASS" for record in controls
        ):
            raise RuntimeError("Both native controls must pass")
        if len(variants) != 1 or variants[0]["activation"] != "ACTIVATED":
            raise RuntimeError("Missing native activation")
    pair_faults = [
        row["browser"]["delivered_sha256"]
        for row in records
        if row["side"] == "variant"
        and row["experiment_id"] in (pair["exact"], pair["weakened"])
    ]
    if len(pair_faults) != 2 or len(set(pair_faults)) != 1:
        raise RuntimeError("The comparison arms received different response bytes")

    for index, operator in enumerate(sorted({row["operator"] for row in entries}), 1):
        matches = [row for row in entries if row["operator"] == operator]
        paired = any("comparison" in row for row in matches)
        side = next(
            row
            for row in matches
            if (
                row["id"] == pair["weakened"]
                if paired
                else row["verdict"]["disposition"] == "DETECTED"
            )
        )
        output = artifacts / f"replay-{index}"
        invoke(
            f"replay-{index}",
            "replay",
            "--plan-file",
            str(plan),
            "--mutant",
            side["id"],
            "--output-dir",
            str(output),
            *libs,
        )
        result = json.loads((output / "report.json").read_bytes())
        if result["entries"] != (matches if paired else [side]) or result.get(
            "comparisons", []
        ) != ([pair] if paired else []):
            raise RuntimeError(f"Replay differs for {operator}")

    for label, member, original, changed, scenario in (
        (
            "ignored-omission",
            "application/index.html",
            'data.deliveryDate ?? "No date"',
            '"Friday"',
            "Required date",
        ),
        (
            "unreached-assertion",
            "step_impl/booking.py",
            "    run_playwright_helper(check_status, page)",
            '    if page.locator("#status").inner_text() == "Booking confirmed":\n        run_playwright_helper(check_status, page)',
            "Exact booking status",
        ),
    ):
        negative = work / label
        shutil.copytree(project, negative)
        source = negative / member
        text = source.read_text(encoding="utf-8")
        if text.count(original) != 1:
            raise RuntimeError(f"The {label} fixture input changed")
        source.write_text(text.replace(original, changed, 1), encoding="utf-8")
        negative_plan = artifacts / f"{label}-plan.json"
        invoke(
            f"{label}-plan",
            "plan",
            "--discover",
            "--output",
            str(negative_plan),
            root=negative,
        )
        selected = next(
            row
            for row in json.loads(negative_plan.read_bytes())["experiments"]
            if row["scenario"] == scenario
        )
        target = artifacts / label
        invoke(
            label,
            "replay",
            "--plan-file",
            str(negative_plan),
            "--mutant",
            selected["id"],
            "--output-dir",
            str(target),
            *libs,
            root=negative,
        )
        result = json.loads((target / "report.json").read_bytes())
        if {row["verdict"]["disposition"] for row in result["entries"]} != {
            "INCONCLUSIVE"
        }:
            raise RuntimeError(f"The {label} negative trial changed the score")
        if (
            label == "unreached-assertion"
            and result["comparisons"][0]["outcome"] != "INCONCLUSIVE"
        ):
            raise RuntimeError(
                "The missing assertion was treated as a measured comparison"
            )
    if files(project) != before:
        raise RuntimeError("The original testware or fixture changed")
    print(
        "Verified eight native verdicts, a paired comparison, five replays, and two negative cases"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--browser-libs", type=Path)
    args = parser.parse_args()
    check(args.python, args.work, args.artifacts, args.browser_libs)
