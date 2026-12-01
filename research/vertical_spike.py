"""Observe the frozen A-02–A-04 cases before implementing a classifier."""

import json
import re
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path
from typing import Any

from browser_spike import APP, SUMMARY, checkout_server, sha256
from gauge_spike import QUALITY, SPEC, GaugeSpike, fixture_hashes

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mutant.workspace import checked_directory, read_member

VERTICAL = Path(__file__).resolve().with_name("vertical")
APP_ORIGINAL = b'{"subtotal":100,"discount":10,"total":90,"status":"confirmed"}\n'
APP_MUTANT = b'{"subtotal":100,"discount":10,"total":100,"status":"confirmed"}\n'
EFFECTIVE = "Effective browser total"
WEAK = "Weak browser status"
VISIT = "Visit the checkout in Chromium"
TOTAL = 'Displayed total is "90"'
STATUS = 'Displayed status is "confirmed"'
FAILURE = "Expected displayed total 90, observed 100"
PLAYWRIGHT_SOURCE = Path("step_impl/playwright_checkout.py")
MEMBERS = (
    Path("manifest.json"),
    SPEC,
    Path("step_impl/__init__.py"),
    Path("step_impl/browser_checkout.py"),
    PLAYWRIGHT_SOURCE,
)


def vertical_inputs() -> dict[Path, bytes]:
    return {path: read_member(VERTICAL, path.as_posix()) for path in MEMBERS}


def prepare_checkout(gauge: GaugeSpike, label: str, inputs: dict[Path, bytes]) -> Path:
    if re.fullmatch(r"[a-z0-9][a-z0-9-]*", label) is None:
        raise ValueError("Invalid checkout run label")
    if inputs.keys() != set(MEMBERS):
        raise ValueError("Unexpected checkout source paths")
    case = checked_directory(gauge.root) / label
    case.mkdir()
    for path in MEMBERS:
        target_file = case / path
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_bytes(inputs[path])
    return case


def run_checkout(
    gauge: GaugeSpike,
    label: str,
    scenario: str,
    *,
    mutate: bool,
    target: str = SUMMARY,
    precondition_fault: bool = False,
    capture_report: bool = True,
    parse_report: bool = True,
    timeout_probe: bool = False,
    watchdog_probe: bool = False,
    variant: dict[Path, bytes] | None = None,
    validate: bool = False,
) -> tuple[Path, int, list[dict[str, Any]], list[tuple[str, str, str | None]]]:
    case = prepare_checkout(
        gauge, label, vertical_inputs() if variant is None else variant
    )
    gauge.env["PYTHONPATH"] = str(VERTICAL.parent)
    if validate:
        gauge.validate(case)
    with checkout_server() as (origin, requests):
        gauge.env.update(
            MUTANT_RESEARCH_ORIGIN=origin,
            MUTANT_RESEARCH_MUTATE=str(int(mutate)),
            MUTANT_RESEARCH_TARGET=target,
            MUTANT_RESEARCH_PRECONDITION_FAULT=str(int(precondition_fault)),
            MUTANT_RESEARCH_TIMEOUT=str(int(timeout_probe)),
            MUTANT_RESEARCH_WATCHDOG=str(int(watchdog_probe)),
        )
        code, events = gauge.invoke(
            case,
            "run",
            ["run", "--verbose", "--install-plugins=false", "--scenario", scenario],
            capture_report=capture_report,
            parse_report=parse_report,
            timeout=10 if watchdog_probe else 20,
        )
    return case, code, events, requests


def main() -> None:
    if version("getgauge") != "0.5.1":
        raise RuntimeError("Use the pinned offline Gauge runner environment")
    if (APP / "summary.json").read_bytes() != APP_ORIGINAL:
        raise RuntimeError("The fixed response differs from the frozen oracle")

    QUALITY.mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="vertical-spike-", dir=QUALITY))
    print(f"Artifacts: {root.relative_to(QUALITY.parent).as_posix()}", flush=True)
    gauge = GaugeSpike(root)
    before = fixture_hashes()
    originals = vertical_inputs()

    for label, scenario, line, mutate, oracle_step, error in (
        ("effective-control-1", EFFECTIVE, 3, False, TOTAL, ""),
        ("effective-control-2", EFFECTIVE, 3, False, TOTAL, ""),
        ("effective-mutant", EFFECTIVE, 3, True, TOTAL, FAILURE),
        ("weak-control", WEAK, 7, False, STATUS, ""),
        ("weak-mutant", WEAK, 7, True, STATUS, ""),
    ):
        case, code, events, requests = run_checkout(
            gauge, label, scenario, mutate=mutate
        )
        start = [e for e in events if e["type"] == "scenarioStart"]
        end = [e for e in events if e["type"] == "scenarioEnd"]
        if (
            len(start) != 1
            or len(end) != 1
            or any((e["name"], e["line"]) != (scenario, line) for e in start + end)
            or start[0]["id"] != end[0]["id"]
            or Path(end[0]["filename"]).resolve() != (case / SPEC).resolve()
            or end[0]["result"]["status"] != ("fail" if error else "pass")
            or code != int(bool(error))
        ):
            raise RuntimeError(f"Unexpected Gauge scenario event in {label}")

        failures = [
            (e["text"], e["message"]) for e in end[0]["result"].get("errors", [])
        ]
        if failures != ([(oracle_step, error)] if error else []):
            raise RuntimeError(f"Gauge failed elsewhere in {label}: {failures}")
        steps = [
            json.loads(raw)
            for raw in (case / "steps.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        if [(s["scenario"], s["step"], s["failed"]) for s in steps] != [
            (scenario, VISIT, False),
            (scenario, oracle_step, bool(error)),
        ]:
            raise RuntimeError(f"Unexpected steps in {label}: {steps}")

        observed = json.loads((case / "browser.json").read_text(encoding="utf-8"))
        if (
            observed["browser_total"] != (100 if mutate else 90)
            or observed["browser_status"] != "confirmed"
            or observed["upstream_sha256"] != sha256(APP_ORIGINAL)
            or observed["browser_sha256"]
            != sha256(APP_MUTANT if mutate else APP_ORIGINAL)
            or observed["mutation_matches"] != int(mutate)
            or observed["mutation_applications"] != int(mutate)
            or requests != [("GET", "/", None), ("GET", "/api/summary", None)]
        ):
            raise RuntimeError(f"Unexpected browser or server observation in {label}")
        if any((case / path).read_bytes() != body for path, body in originals.items()):
            raise RuntimeError(f"An experiment edited its Gauge source in {label}")
        print(
            json.dumps(
                {
                    **gauge.results[-1],
                    "steps": steps,
                    "browser": observed,
                    "requests": requests,
                }
            ),
            flush=True,
        )

    if fixture_hashes() != before or any(
        (VERTICAL / path).read_bytes() != body for path, body in originals.items()
    ):
        raise RuntimeError("The original application or Gauge sources changed")


if __name__ == "__main__":
    main()
