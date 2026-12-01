"""Check minimal edits and reject syntax outside the declared operator subset."""

import unittest
from dataclasses import replace
from typing import cast

from mutant.identity import canonical_id
from mutant.testware import (
    Operator,
    Target,
    UnsupportedTestware,
    apply,
    gauge_selection,
    plan,
)

SPEC = (
    '# Çheckout\r\n\r\n## Other\r\n* Total is "90"\r\n\r\n'
    '## Selected\r\n* Open checkout\r\n* Total is "90"\r\n'
).encode()
PYTHON = (
    "from playwright.sync_api import Page, expect\r\n"
    "\r\n# Preserve this comment and the line endings.\r\n"
    "def run(page: Page) -> None:\r\n"
    '    page.locator("#status").click(timeout=500)\r\n'
    '    expect(page.locator("#prix-é")).to_have_text("90", timeout=500)\r\n'
).encode()
REMOVE = Target(
    Operator.GAUGE_REMOVE, "specs/checkout.spec", "Selected", "Open checkout"
)
ARGUMENT = Target(
    Operator.GAUGE_ARGUMENT, REMOVE.member, "Selected", 'Total is "90"', "100"
)
ACTION = Target(Operator.PLAYWRIGHT_REMOVE, "step_impl/checkout.py", "run", "#status")
ASSERTION = Target(Operator.PLAYWRIGHT_INVERT, ACTION.member, "run", "#prix-é")


class TestwarePlanTests(unittest.TestCase):
    def test_gauge_selection_reports_exact_heading_and_steps(self) -> None:
        self.assertEqual(
            gauge_selection(SPEC, "Selected"), (6, ("Open checkout", 'Total is "90"'))
        )
        self.assertEqual(
            gauge_selection(apply(plan(REMOVE, SPEC), SPEC), "Selected"),
            (6, ('Total is "90"',)),
        )
        with self.assertRaisesRegex(
            UnsupportedTestware, "selected Gauge scenario is missing"
        ):
            gauge_selection(SPEC, "selected")
        for invalid in (
            b"",
            b"# Heading\n",
            b"# Heading\n## Empty\n",
            b"# Heading\n## Selected\n* -\n",
        ):
            with self.subTest(invalid=invalid), self.assertRaises(UnsupportedTestware):
                gauge_selection(invalid, "Selected")

    def test_selected_python_lines_are_singular_and_standalone(self) -> None:
        multiline = PYTHON.replace(
            b'.to_have_text("90", timeout=500)',
            b'.to_have_text(\r\n        "90", timeout=500)',
        )
        with self.assertRaisesRegex(UnsupportedTestware, "must occupy one line"):
            plan(ASSERTION, multiline)
        with self.assertRaisesRegex(UnsupportedTestware, "Empty Playwright source"):
            plan(ASSERTION, b"# only a comment\n")
        with self.assertRaisesRegex(UnsupportedTestware, "dedicated synchronous"):
            plan(ASSERTION, b"import os\n")
        with self.assertRaisesRegex(UnsupportedTestware, "Unknown operator"):
            plan(replace(ASSERTION, operator=cast(Operator, "none")), PYTHON)

    def test_experiment_input_fingerprint_covers_canonical_inputs(self) -> None:
        first = {"scenario": "Original", "files": {"a": "x", "b": "y"}}
        self.assertEqual(
            canonical_id(first),
            canonical_id({"files": {"b": "y", "a": "x"}, "scenario": "Original"}),
        )
        self.assertNotEqual(
            canonical_id(first), canonical_id({**first, "scenario": "Next"})
        )
        self.assertNotEqual(
            canonical_id(first), canonical_id({**first, "files": {"a": "x"}})
        )

    def test_exact_bytes_lines_and_ids_for_all_operators(self) -> None:
        for target, source, before, after, site_line, scenario_line in (
            (REMOVE, SPEC, b"* Open checkout\r\n", b"", 7, 6),
            (ARGUMENT, SPEC, b'* Total is "90"\r\n', b'* Total is "100"\r\n', 8, 6),
            (
                ACTION,
                PYTHON,
                b'    page.locator("#status").click(timeout=500)\r\n',
                b"",
                5,
                None,
            ),
            (ASSERTION, PYTHON, b".to_have_text", b".not_to_have_text", 6, None),
        ):
            with self.subTest(target=target.operator):
                first = plan(target, source)
                expected = source[::-1].replace(before[::-1], after[::-1], 1)[::-1]
                self.assertEqual(apply(first, source), expected)
                self.assertEqual(
                    (first.line, first.scenario_line), (site_line, scenario_line)
                )
                self.assertEqual(first.id, plan(target, source).id)
                self.assertEqual(len(first.id), 64)
                self.assertNotEqual(first.before, first.after)
        self.assertNotEqual(plan(REMOVE, SPEC).id, plan(ARGUMENT, SPEC).id)
        self.assertNotEqual(
            plan(REMOVE, SPEC).id, plan(replace(REMOVE, member="other.spec"), SPEC).id
        )

    def test_gauge_rejects_ambiguous_malformed_and_unsupported_sites(self) -> None:
        for body in (
            SPEC + b"\r\n## Selected\r\n* Open checkout\r\n",
            SPEC + b"\r\n## Selected \r\n* Open checkout\r\n",
            SPEC.replace(b"* Open checkout", b"* Open checkout\r\n* Open checkout"),
            SPEC.replace(b"* Open checkout", b"* <Dynamic>"),
            SPEC.replace(b"* Open checkout", b"* Open checkout\r\n  | table |"),
            SPEC.replace(b"## Other", b"* Setup\r\n## Other"),
            SPEC.replace(b"Selected", b"Another"),
            SPEC.removesuffix(b'* Total is "90"\r\n'),
        ):
            with self.subTest(body=body), self.assertRaises(UnsupportedTestware):
                plan(REMOVE, body)
        for replacement in ("90", '100" then "200', "100\n* More", ""):
            with (
                self.subTest(replacement=replacement),
                self.assertRaises(UnsupportedTestware),
            ):
                plan(replace(ARGUMENT, replacement=replacement), SPEC)
        two_args = SPEC.replace(b'Total is "90"', b'Total is "90" and "100"')
        with self.assertRaises(UnsupportedTestware):
            plan(replace(ARGUMENT, site='Total is "90" and "100"'), two_args)

    def test_playwright_rejects_unknown_binding_actions_and_matchers(self) -> None:
        for before, after in (
            (b"import Page, expect", b"import Page, expect as check"),
            (b"def run", b"async def run"),
            (b"-> None", b"-> side_effect()"),
            (b"page: Page", b"page: OtherPage"),
            (b"expect(page.", b"other(page."),
            (b"to_have_text", b"to_have_value"),
            (b".click", b".fill"),
            (b".click", b".get_by_text('Status').click"),
            (b".click(timeout=500)", b".click(timeout=duration())"),
            (b"    page.locator", b"    page = page\r\n    page.locator"),
            (b"    expect", b"    expect = other\r\n    expect"),
            (b'"90", timeout=500)', b'"90", timeout=500) # retain'),
            (b"timeout=500)", b"timeout=500"),
        ):
            with (
                self.subTest(before=before, after=after),
                self.assertRaises(UnsupportedTestware),
            ):
                plan(ASSERTION, PYTHON.replace(before, after))
        first = PYTHON.splitlines(keepends=True)[-2]
        with self.assertRaises(UnsupportedTestware):
            plan(ACTION, PYTHON + first)
        with self.assertRaises(UnsupportedTestware):
            plan(ACTION, PYTHON.removesuffix(PYTHON.splitlines(keepends=True)[-1]))

    def test_confirmed_inverse_and_replay_staleness(self) -> None:
        inverse = apply(plan(ASSERTION, PYTHON), PYTHON)
        self.assertEqual(apply(plan(ASSERTION, inverse), inverse), PYTHON)
        edit = plan(ASSERTION, PYTHON)
        with self.assertRaisesRegex(ValueError, "does not match"):
            apply(edit, PYTHON + b"\n")
        with self.assertRaisesRegex(ValueError, "does not match"):
            apply(replace(edit, replacement=b"other"), PYTHON)
        with self.assertRaises(ValueError):
            plan(replace(REMOVE, member="../checkout.spec"), SPEC)

    def test_encoding_source_limits_and_unselected_text(self) -> None:
        for source in (
            b"# coding: latin-1\r\n" + PYTHON,
            PYTHON + b"\xff",
            PYTHON + b"\x00",
            b"#" * (256 * 1024 + 1),
        ):
            with (
                self.subTest(source_size=len(source)),
                self.assertRaises(UnsupportedTestware),
            ):
                plan(ASSERTION, source)
