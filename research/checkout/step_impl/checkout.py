"""Gauge steps for the fixed research fixture."""

import json
from pathlib import Path

from getgauge.python import before_scenario, step

checkout: dict[str, int] = {}


def read_total() -> None:
    path = Path(__file__).resolve().parents[1] / "app" / "summary.json"
    checkout["total"] = int(json.loads(path.read_bytes())["total"])


@before_scenario
def reset_checkout() -> None:
    checkout.clear()


@step("Open checkout")
def open_checkout() -> None:
    # Keep the setup comment when comparing the two renderers.
    read_total()
    checkout.setdefault("total", 0)


@step("Total is <expected>")
def total_is(expected: str) -> None:
    actual = checkout.get("total")
    assert actual == int(expected), f"Expected total {expected}, observed {actual}"
