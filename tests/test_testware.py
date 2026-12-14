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
    gauge_argument,
    gauge_selection,
    gauge_step_signature,
    plan,
    playwright_assertions,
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
CATALOG_SCENARIO = "Results are sorted by price"
CATALOG_STEPS = (
    "Prepare the catalog",
    'Set region "Łódź, Polska" and filter "50% rabatu"',
    'Open path "/catalog?sort=price&limit=10#results"',
    'Address is "https://example.test/catalog?sort=price&limit=10#results"',
    r'Check "quoted \"ö\" and \\ slash\t\n\q <file:name> {static} | 😀"',
    'Compare "" and "  "',
    '"Leading argument" is recognized',
)


class TestwarePlanTests(unittest.TestCase):
    def test_gauge_swaps_only_adjacent_action_bodies_after_setup(self) -> None:
        first = '* Choose "Łódź"'
        second = "* Calculate preview"
        header = "# Booking\r\n## Selected\n* Setup\r\n"
        target = replace(
            REMOVE, operator=Operator.GAUGE_SWAP, site=first[2:], replacement=second[2:]
        )
        for final in ("", "\n", "\r\n"):
            source = (header + first + "\r\n" + second + final).encode()
            edit = plan(target, source)
            expected = (header + second + "\r\n" + first + final).encode()
            self.assertEqual(edit.line, 4)
            self.assertEqual(edit.start, len(header.encode()))
            self.assertEqual(edit.end, len(source) - len(final))
            self.assertEqual(apply(edit, source), expected)
            self.assertEqual(
                gauge_selection(expected, "Selected")[1],
                ("Setup", second[2:], first[2:]),
            )
        for invalid_source, invalid in (
            (
                header + first + "\r\n" + second,
                replace(target, site="Setup", replacement=first[2:]),
            ),
            (header + first + "\r\nDescription\n" + second, target),
            (header + first + "\n" + second + "\n" + second, target),
            (header + second + "\n" + first, target),
            (header + first + "\n" + second, replace(target, replacement="Missing")),
        ):
            with (
                self.subTest(source=invalid_source, invalid=invalid),
                self.assertRaises(UnsupportedTestware),
            ):
                plan(invalid, invalid_source.encode())

    def test_playwright_fill_edit_preserves_options_and_binds_the_later_assertion(
        self,
    ) -> None:
        header = b"from playwright.sync_api import Page, expect\r\n\r\ndef run(page: Page) -> None:\r\n"
        call = b'    page.locator("#color").fill("blue", timeout=400)\r\n'
        assertion = (
            b'    expect(page.locator("#result")).to_have_text("Blue chair")\r\n'
        )
        source = header + call + assertion
        target = replace(
            ACTION,
            operator=Operator.PLAYWRIGHT_INPUT,
            site="#color",
            original="blue",
            replacement='Grünes "Licht"',
        )
        edit = plan(target, source)
        self.assertEqual(edit.original, b'"blue"')
        self.assertEqual(edit.assertion_line, 5)
        self.assertIsNone(edit.scenario_line)
        with self.assertRaisesRegex(UnsupportedTestware, "Unknown action"):
            plan(replace(ASSERTION, site="#result"), source)
        self.assertEqual(
            apply(edit, source),
            source.replace(b'"blue"', '"Grünes \\"Licht\\""'.encode(), 1),
        )
        for invalid in (
            replace(target, original="stale"),
            replace(target, replacement="blue"),
            replace(target, replacement="a" * 161),
            replace(target, replacement="two\nlines"),
            replace(target, replacement=None),
            replace(target, site="div"),
            replace(target, argument=1),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(UnsupportedTestware):
                plan(invalid, source)
        for body in (
            call,
            assertion + call,
            call + assertion + assertion,
            call + assertion.replace(b"to_have_text", b"not_to_have_text"),
            call.replace(b'"blue"', b"color") + assertion,
            call.replace(b'"#color"', b'"div"') + assertion,
            call + assertion.replace(b".to_have_text(", b".to_have_text(\n        "),
        ):
            with self.subTest(body=body), self.assertRaises(UnsupportedTestware):
                plan(
                    replace(target, site="div") if b'"div"' in body else target,
                    header + body,
                )

    def test_playwright_weakening_is_a_single_matcher_edit(self) -> None:
        header = b"from playwright.sync_api import Page, expect\n\ndef run(page: Page) -> None:\n"
        call = (
            b'    expect(page.locator("#status")).to_have_text("Booked", timeout=500)\n'
        )
        target = replace(
            ASSERTION,
            operator=Operator.PLAYWRIGHT_WEAKEN,
            site="#status",
            original="Booked",
        )
        source = header + call
        edit = plan(target, source)
        self.assertEqual(edit.original, b"to_have_text")
        self.assertEqual(
            apply(edit, source), source.replace(b"to_have_text", b"to_contain_text", 1)
        )
        for invalid in (
            replace(target, original="stale"),
            replace(target, replacement="other"),
            replace(target, site="#other"),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(UnsupportedTestware):
                plan(invalid, source)
        for body in (call + call, call.replace(b"to_have_text", b"not_to_have_text")):
            with self.subTest(body=body), self.assertRaises(UnsupportedTestware):
                plan(target, header + body)

    def test_replacement_checks_index_and_changes_only_the_selected_literal(
        self,
    ) -> None:
        step = 'Set region "Łódź" and delivery "Courier"'
        source = f"# Catalog\r\n## Selected\r\n* Setup\r\n* {step}\r\n".encode()
        target = replace(
            ARGUMENT, site=step, replacement="Pickup", argument=1, original="Courier"
        )
        edit = plan(target, source)
        self.assertEqual(edit.start, source.index(b"Courier"))
        self.assertEqual(apply(edit, source), source.replace(b"Courier", b"Pickup", 1))
        for invalid in (
            replace(target, argument=-1),
            replace(target, argument=2),
            replace(target, original="Pickup"),
            replace(target, original=None),
            replace(target, argument=None),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(UnsupportedTestware):
                plan(invalid, source)

    def test_visibility_count_and_locator_edits_preserve_unselected_bytes(self) -> None:
        source = b'from playwright.sync_api import Page, expect\r\n\r\ndef run(page: Page) -> None:\r\n    expect(page.locator("#x")).to_be_visible(timeout=500)\r\n    expect(page.locator("li")).to_have_count(2)\r\n    expect(page.locator("#label")).to_have_text("open")\r\n'
        for site, matcher in (("#x", b"to_be_visible"), ("li", b"to_have_count")):
            target = replace(ASSERTION, site=site)
            changed = apply(plan(target, source), source)
            self.assertEqual(changed, source.replace(matcher, b"not_" + matcher, 1))
            self.assertEqual(apply(plan(target, changed), changed), source)
        target = replace(
            ASSERTION,
            operator=Operator.PLAYWRIGHT_LOCATOR,
            site="#label",
            replacement="#other",
        )
        self.assertEqual(
            apply(plan(target, source), source),
            source.replace(b'"#label"', b'"#other"', 1),
        )
        for invalid in (
            replace(target, replacement="#label"),
            replace(target, replacement="div"),
            replace(target, site="#x"),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(UnsupportedTestware):
                plan(invalid, source)
        with self.assertRaises(UnsupportedTestware):
            plan(
                replace(ASSERTION, site="li"),
                source.replace(b"count(2)", b"count(True)"),
            )

    def test_gauge_metadata_and_static_arguments_preserve_utf8_bytes(self) -> None:
        head = (
            "# Cátalog\nTags: smoke,\n  catalog, quality\n\n"
            "The specification covers catalog filters.\n\n"
            f"## {CATALOG_SCENARIO}\n  TaGs : sorting,\n\tregression\n\n"
            "This scenario compares the region and result address.\n\n"
        )
        text = (
            head
            + "".join(f"* {step}\n" for step in CATALOG_STEPS[:3])
            + "A description between two executable steps.\n"
            + "".join(f"* {step}\n" for step in CATALOG_STEPS[3:])
        )
        for ending in ("\n", "\r\n"):
            with self.subTest(ending=repr(ending)):
                source = text.replace("\n", ending).encode()
                self.assertEqual(
                    gauge_selection(source, CATALOG_SCENARIO), (7, CATALOG_STEPS)
                )
                remove = Target(
                    Operator.GAUGE_REMOVE,
                    "specs/catalog.spec",
                    CATALOG_SCENARIO,
                    CATALOG_STEPS[1],
                )
                removed = plan(remove, source)
                step_bytes = f"* {CATALOG_STEPS[1]}{ending}".encode()
                self.assertEqual((removed.line, removed.scenario_line), (14, 7))
                self.assertEqual(removed.start, source.index(step_bytes))
                self.assertEqual(removed.end, removed.start + len(step_bytes))
                self.assertEqual(
                    apply(removed, source), source.replace(step_bytes, b"", 1)
                )

                change = replace(
                    remove,
                    operator=Operator.GAUGE_ARGUMENT,
                    site=CATALOG_STEPS[4],
                    replacement="Łódź, Polska",
                )
                changed = plan(change, source)
                old_value = CATALOG_STEPS[4][7:-1].encode()
                self.assertEqual((changed.line, changed.scenario_line), (18, 7))
                self.assertEqual(
                    (changed.start, changed.end),
                    (
                        source.index(old_value),
                        source.index(old_value) + len(old_value),
                    ),
                )
                self.assertEqual(
                    apply(changed, source),
                    source.replace(old_value, "Łódź, Polska".encode(), 1),
                )
                with self.assertRaises(UnsupportedTestware):
                    plan(replace(change, site=CATALOG_STEPS[1]), source)

    def test_gauge_empty_argument_and_escape_equivalence(self) -> None:
        for literal, replacement in (("", "Filled"), (r"\q", "Different")):
            source = SPEC.replace(b'"90"', f'"{literal}"'.encode())
            target = replace(
                ARGUMENT, site=f'Total is "{literal}"', replacement=replacement
            )
            edit = plan(target, source)
            self.assertEqual(edit.original, literal.encode())
            self.assertEqual(
                apply(edit, source),
                source[: edit.start] + replacement.encode() + source[edit.end :],
            )
        with self.assertRaises(UnsupportedTestware):
            plan(replace(ARGUMENT, site=r'Total is "\q"', replacement="q"), source)

    def test_gauge_rejects_unterminated_arguments_with_source_line(self) -> None:
        for bad in (b'Total is "90', b'Total is "90\\"', b'Total is "90\\'):
            with (
                self.subTest(bad=bad),
                self.assertRaisesRegex(
                    UnsupportedTestware, r"Unterminated Gauge static argument.*line 8"
                ),
            ):
                gauge_selection(
                    SPEC.removesuffix(b'Total is "90"\r\n') + bad + b"\r\n", "Selected"
                )

    def test_gauge_argument_values_and_hook_signatures_follow_native_escaping(
        self,
    ) -> None:
        spelling = r'"\"quoted\" \\ \t\n\r\q\u0041"'
        value = '"quoted" \\ \t\nrqu0041'
        first, last, actual = gauge_argument(f"Read {spelling}")
        self.assertEqual((first, last, actual), (6, 4 + len(spelling), value))
        self.assertEqual(gauge_step_signature(f'""{spelling} is read'), "{}{} is read")
        unicode_step = 'Total is "a\x85b\u2028c\u2029d"'
        prefix = SPEC.removesuffix(b'Total is "90"\r\n')
        source = prefix + unicode_step.encode()
        edit = plan(replace(ARGUMENT, site=unicode_step), source)
        self.assertEqual(
            (edit.line, edit.original), (8, "a\x85b\u2028c\u2029d".encode())
        )
        self.assertEqual(apply(edit, source), prefix + b'Total is "100"')

    def test_gauge_cannot_delete_a_step_that_ends_pending_tag_continuation(
        self,
    ) -> None:
        unsafe = b"# Catalog\n## Selected\n* Prepare\nTags: smoke,\n* Candidate\n  additional\n* Verify\n"
        target = replace(REMOVE, site="Candidate")
        with self.assertRaisesRegex(
            UnsupportedTestware, "Unfinished Gauge tag list.*line 5"
        ):
            plan(target, unsafe)
        safe = unsafe.replace(b"  additional\n", b"").replace(
            b"Tags: smoke,\n", b"Tags: smoke,\n  additional\n"
        )
        self.assertEqual(
            apply(plan(target, safe), safe), safe.replace(b"* Candidate\n", b"")
        )
        for separator, diagnostic in (
            (b"additional", "Indent the Gauge tag continuation"),
            (b"Tags: additional", "Duplicate Gauge tags"),
        ):
            with (
                self.subTest(separator=separator),
                self.assertRaisesRegex(UnsupportedTestware, diagnostic),
            ):
                plan(target, safe.replace(b"  additional", separator))

    def test_gauge_enforces_native_line_byte_limit_for_originals_and_variants(
        self,
    ) -> None:
        head = b"# Catalog\n## Selected\n"
        for ending in (b"\n", b"\r\n", b""):
            with self.subTest(ending=ending):
                # The scanner accepts 65,536 bytes including LF, or 65,535 at EOF.
                allowed = 65536 if ending else 65535
                pad_size = allowed - len(b'* Value ""') - len(ending)
                literal = "ż" * (pad_size // 2) + "a" * (pad_size % 2)
                body = f'* Value "{literal}"'.encode()
                self.assertEqual(
                    gauge_selection(head + body + ending, "Selected"),
                    (2, (f'Value "{literal}"',)),
                )
                with self.assertRaisesRegex(
                    UnsupportedTestware, "Gauge line 3 exceeds"
                ):
                    gauge_selection(head + body + b"x" + ending, "Selected")

        long_step_prefix = "A" * (65536 - len(b'*  "7"\n'))
        step = f'{long_step_prefix} "7"'
        source = head + f"* {step}\n".encode()
        with self.assertRaisesRegex(UnsupportedTestware, "Gauge line 3 exceeds"):
            plan(replace(ARGUMENT, site=step, replacement="123"), source)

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
            SPEC.replace(
                b"* Open checkout", b'* Open checkout\r\n  """\r\nvalue\r\n  """'
            ),
            SPEC.replace(b"* Open checkout", b"* Open checkout\r\n  Table: input.csv"),
            SPEC.replace(b"* Open checkout", b"* Open checkout\r\n___"),
            SPEC.replace(
                b"* Open checkout", b"Alternate heading\r\n---\r\n* Open checkout"
            ),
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
            (b"to_have_text", b"to_have_css"),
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

    def test_additional_playwright_matchers_invert_only_the_name(self) -> None:
        original_call = b'to_have_text("90", timeout=500)'
        for matcher, arguments in (
            (b"to_have_value", b'"DE", '),
            (b"to_be_enabled", b""),
            (b"to_be_disabled", b""),
            (b"to_be_checked", b""),
            (b"to_contain_text", '"Dostępny", '.encode()),
            (b"to_have_attribute", b'"aria-expanded", "true", '),
            (b"to_have_accessible_name", b'"Close dialog", '),
        ):
            with self.subTest(matcher=matcher):
                call = matcher + b"(" + arguments + b"timeout=500)"
                source = PYTHON.replace(original_call, call)
                inverse = PYTHON.replace(original_call, b"not_" + call)
                self.assertEqual(
                    playwright_assertions(source, "run"), (ASSERTION.site,)
                )
                self.assertEqual(
                    playwright_assertions(inverse, "run"), (ASSERTION.site,)
                )
                self.assertEqual(apply(plan(ASSERTION, source), source), inverse)
                self.assertEqual(apply(plan(ASSERTION, inverse), inverse), source)

    def test_additional_playwright_matchers_reject_unsupported_arguments(self) -> None:
        for call in (
            b"to_have_value(expected)",
            b"to_be_checked(checked=False)",
            b"not_to_be_enabled(True)",
            b"to_be_disabled(1)",
            b'to_contain_text(["Available"])',
            b'to_have_attribute("aria-expanded")',
            b'not_to_have_attribute("aria-expanded", True)',
            b'to_have_attribute("", "true")',
            b'to_have_accessible_name("Close", ignore_case=True)',
        ):
            with self.subTest(call=call), self.assertRaises(UnsupportedTestware):
                plan(
                    ASSERTION, PYTHON.replace(b'to_have_text("90", timeout=500)', call)
                )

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
