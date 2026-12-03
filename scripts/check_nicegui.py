"""Check the live NiceGUI example against its frozen acceptance oracle."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {"Visibility oracle": "SURVIVED", "Value oracle": "DETECTED"}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def check(app_python: Path, output: Path) -> None:
    output = output.absolute()
    output.mkdir()
    plan = output / "plan.json"
    run = output / "run"

    def invoke(command: str, *args: str, expected: int = 0) -> None:
        module = "mutant.cli" if command == "report" else "examples.nicegui_demo"
        result = subprocess.run(
            [sys.executable, "-m", module, command, *args],
            cwd=ROOT,
            timeout=160,
            capture_output=True,
            check=False,
        )
        with (output / f"{command}-{expected}.txt").open("xb") as log:
            log.write(result.stdout + result.stderr)
        require(
            result.returncode == expected,
            f"{command}: expected exit {expected}, got {result.returncode}",
        )

    def evidence(directory: Path) -> list[dict]:
        return [
            json.loads(row)
            for row in (directory / "evidence.jsonl").read_text().splitlines()
        ]

    invoke("plan", "--output", str(plan))
    flags = ("--app-python", str(app_python.absolute()))
    base = (*flags, "--plan-file", str(plan))
    invoke("run", *base, "--output-dir", str(run))
    report = json.loads((run / "report.json").read_text())
    require(
        report["status"] == "COMPLETE" and len(report["entries"]) == 2,
        "Incomplete campaign",
    )
    require(
        {row["scenario"]: row["verdict"]["disposition"] for row in report["entries"]}
        == EXPECTED,
        "Campaign verdicts disagree with the oracle",
    )
    records = evidence(run)
    require(len(records) == 6, "Expected two controls and a variant for each scenario")
    upstream = {row["browser"]["upstream_sha256"] for row in records}
    require(
        len(upstream) == 1 and None not in upstream,
        "The server's update differed between trials",
    )
    variants = []
    for scenario in EXPECTED:
        first, second, variant = [row for row in records if row["scenario"] == scenario]
        for control in (first, second):
            browser = control["browser"]
            require(
                (
                    control["side"],
                    control["transport"],
                    control["outcome"],
                    browser["observed_text"],
                    browser["matches"],
                    browser["applications"],
                )
                == ("control", "PASSTHROUGH", "PASS", "Available items: 7", 1, 0)
                and browser["forwarded_sha256"] == browser["upstream_sha256"],
                "Control did not show the unchanged update",
            )
        browser = variant["browser"]
        require(
            (
                variant["side"],
                variant["transport"],
                variant["activation"],
                browser["observed_text"],
                browser["matches"],
                browser["applications"],
            )
            == ("variant", "APPLIED", "ACTIVATED", "Available items: 12", 1, 1)
            and browser["forwarded_sha256"] != browser["upstream_sha256"],
            "Variant did not prove display of the replacement",
        )
        variants.append(variant)
    weak, value = variants
    require(
        weak["outcome"] == "PASS" and weak["assertion"] is None,
        "Visibility oracle failed",
    )
    require(
        value["outcome"] == "ASSERTION_FAIL"
        and value["attribution"] == "RELEVANT_ASSERTION"
        and value["assertion"]["step"] == "The availability label shows seven items"
        and value["assertion"]["failure"]
        == "Expected Available items: 7, observed Available items: 12",
        "The value oracle failure was not attributable",
    )
    require(
        weak["browser"] == value["browser"],
        "The scenarios received different mutations",
    )

    diagnostics = output / "diagnostics"
    invoke("diagnostics", *base, "--output-dir", str(diagnostics))
    require(
        [
            (row["transport"], row["activation"], row["browser"]["applications"])
            for row in evidence(diagnostics)
        ]
        == [("NO_MATCH", "NOT_ACTIVATED", 0), ("TRANSPORT_ERROR", "UNKNOWN", 0)],
        "Diagnostics did not distinguish a miss from a connection failure",
    )

    replay = output / "replay"
    selected = next(
        row for row in report["entries"] if row["scenario"] == "Value oracle"
    )
    invoke("replay", *base, "--mutant", selected["id"], "--output-dir", str(replay))
    replayed = json.loads((replay / "report.json").read_text())
    require(
        replayed["fingerprint"] == report["fingerprint"]
        and replayed["entries"] == [selected],
        "Replay changed the selected result",
    )
    stale_plan = output / "stale-plan.json"
    stale_plan.write_bytes(plan.read_bytes() + b"\n")
    stale_run = output / "stale-run"
    invoke(
        "replay",
        *flags,
        "--plan-file",
        str(stale_plan),
        "--mutant",
        selected["id"],
        "--output-dir",
        str(stale_run),
        expected=2,
    )
    require(not stale_run.exists(), "A stale plan reached native execution")
    regenerated = output / "regenerated.html"
    invoke("report", "--input", str(run / "report.json"), "--output", str(regenerated))
    require(
        regenerated.read_bytes() == (run / "report.html").read_bytes(),
        "HTML regeneration differed",
    )
    print("Passed NG-01, NG-02, NG-03, NG-04 live diagnostics and NG-06.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-python", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    check(args.app_python, args.output)
