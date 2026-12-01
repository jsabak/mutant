"""Fixed Gauge steps and evidence hook for the checkout vertical proof."""

import json
import os
from collections.abc import Callable
from pathlib import Path

from browser_spike import SUMMARY, observe
from getgauge.python import ExecutionContext, after_step, step
from playwright.sync_api import Page, sync_playwright

from step_impl.playwright_checkout import exercise_playwright

observation: dict[str, object] = {}


@step("Visit the checkout in Chromium")
def visit_checkout() -> None:
    _visit()


def _visit(
    exercise: Callable[[Page, dict[str, object]], None] | None = None,
) -> None:
    origin = os.environ["MUTANT_RESEARCH_ORIGIN"]
    mutate = os.environ["MUTANT_RESEARCH_MUTATE"] == "1"
    observation.clear()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(timeout=15_000)
        try:

            def record_and_exercise(page: Page, observed: dict[str, object]) -> None:
                _record_browser({**observed, "chromium": browser.version})
                if exercise is not None:
                    exercise(page, observed)

            observation.update(
                observe(
                    browser,
                    origin,
                    mutate=mutate,
                    target=os.environ.get("MUTANT_RESEARCH_TARGET", SUMMARY),
                    timeout_probe=os.environ.get("MUTANT_RESEARCH_TIMEOUT") == "1",
                    watchdog_probe=os.environ.get("MUTANT_RESEARCH_WATCHDOG") == "1",
                    exercise=record_and_exercise if exercise is not None else None,
                )
            )
            observation["chromium"] = browser.version
        finally:
            browser.close()
    _record_browser(observation)


def _record_browser(observed: dict[str, object]) -> None:
    Path("browser.json").write_text(json.dumps(observed), encoding="utf-8")


@step("Exercise Playwright checkout controls")
def exercise_checkout() -> None:
    def marked_exercise(page: Page, _observed: dict[str, object]) -> None:
        loaded = Path(exercise_playwright.__code__.co_filename)
        expected = Path.cwd() / "step_impl/playwright_checkout.py"
        if loaded != expected:
            raise RuntimeError(
                "The Playwright helper was loaded outside the run workspace"
            )
        Path("testware-before.txt").write_bytes(b"entered copied helper\n")
        exercise_playwright(page)
        Path("testware-after.txt").write_bytes(b"returned\n")

    _visit(marked_exercise)


@step("Displayed total is <expected>")
def displayed_total(expected: str) -> None:
    actual = observation["browser_total"]
    assert actual == int(expected), (
        f"Expected displayed total {expected}, observed {actual}"
    )


@step("Displayed status is <expected>")
def displayed_status(expected: str) -> None:
    actual = observation["browser_status"]
    assert actual == expected, (
        f"Expected displayed status {expected}, observed {actual}"
    )


@step("Check the unrelated checkout precondition")
def check_precondition() -> None:
    if os.environ.get("MUTANT_RESEARCH_PRECONDITION_FAULT") == "1":
        raise RuntimeError("Synthetic checkout precondition unavailable")


@after_step
def record_step(context: ExecutionContext) -> None:
    event = {
        "scenario": context.scenario.name,
        "step": context.step.text,
        "failed": context.step.is_failing,
        "message": context.step.error_message or "",
    }
    with Path("steps.jsonl").open("a", encoding="utf-8") as output:
        output.write(json.dumps(event) + "\n")
