"""Verify the synthetic project plan and the bounded extension contract."""

import hashlib
import json
import platform
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr
from dataclasses import replace
from io import StringIO
from pathlib import Path
from typing import cast
from unittest.mock import patch

from mutant.campaign import Exit
from mutant.cli import main
from mutant.extensions import ArgumentOperator, OperatorRegistry
from mutant.identity import canonical_id
from mutant.probe import (
    HTTP_REMOVE,
    HTTP_REMOVE_ITEM,
    Probe,
    fixture_path,
    loopback_origin,
    strict_object,
)
from mutant.project import VERSIONS, Oracle, load_project
from mutant.testware import UnsupportedTestware, apply

INVENTORY = Path(__file__).resolve().parents[1] / "examples/inventory"
OPERATORS = INVENTORY.with_name("operators")
NEXT_OPERATORS = INVENTORY.with_name("next_operators")


class DiscoveryTests(unittest.TestCase):
    def test_http_removal_requires_exact_values_and_preserves_surviving_members(
        self,
    ) -> None:
        source = b'{"date":"Friday","slots":[{"first":1,"second":2},17,17],"keep":{"z":0,"a":-0.0}}\n'
        field = Probe("date", "#date", "Friday", None, ["Friday", "Missing"], True)
        self.assertEqual(field.operator, HTTP_REMOVE)
        self.assertEqual(
            field.replacement(source),
            b'{"slots":[{"first":1,"second":2},17,17],"keep":{"z":0,"a":-0.0}}\n',
        )
        self.assertEqual(
            (field.observation(False), field.observation(True)), ("Friday", "Missing")
        )
        with self.assertRaisesRegex(ValueError, "declared original"):
            field.replacement(b'{"date":null}')
        with self.assertRaisesRegex(ValueError, "declared original"):
            field.replacement(b'{"slots":[]}')

        array = Probe(
            "slots",
            "#slots",
            [{"second": 2, "first": 1}, 17, 17],
            [{"second": 2, "first": 1}, 17],
            ["3", "2"],
            2,
        )
        self.assertEqual(array.operator, HTTP_REMOVE_ITEM)
        self.assertEqual(
            array.replacement(source),
            b'{"date":"Friday","slots":[{"first":1,"second":2},17],"keep":{"z":0,"a":-0.0}}\n',
        )
        self.assertEqual(
            Probe("slots", "#slots", [17], [], ["1", "0"], 0).replacement(
                b'{"slots":[17]}'
            ),
            b'{"slots":[]}\n',
        )
        for options in (
            {"display": None},
            {"display": ["3", "3"]},
            {"remove": False},
            {"remove": -1},
            {"remove": 3},
            {"remove": True},
            {"changed": [{"first": 2}, 17]},
            {"changed": None},
            {"original": "Friday"},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                replace(array, **options)

    def test_booking_plan_preserves_exact_operator_targets_and_pair(self) -> None:
        project = load_project(NEXT_OPERATORS, "discovery.toml", discover=True)
        document = project.plan_data()
        self.assertEqual(len(document["experiments"]), 8)
        self.assertEqual(document["discovery"]["skipped"], [])
        self.assertTrue(project.originals_intact())
        trials = {
            trial.row.scenario: trial
            for trial in project.trials
            if trial.row.comparison is None
        }
        self.assertIsNone(trials["Required date"].probe.changed)
        self.assertEqual(trials["Exact slot count"].probe.changed, ["09:00"])
        self.assertEqual(trials["Color filter"].row.operator, "python.pw.input.replace")
        self.assertEqual(
            trials["Preview currency"].mutant_selection.steps,
            (
                "Open the booking preview",
                "Calculate the price preview",
                "Choose EUR",
                "The preview uses EUR",
            ),
        )
        pair = tuple(t for t in project.trials if t.row.comparison is not None)
        exact, weak = sorted(
            pair, key=lambda t: bool(t.row.comparison and t.row.comparison.weakened)
        )
        assert exact.row.comparison is not None and weak.row.comparison is not None
        self.assertEqual(exact.row.comparison.id, weak.row.comparison.id)
        self.assertNotEqual(exact.row.id, weak.row.id)
        self.assertEqual(exact.probe, weak.probe)
        self.assertEqual(exact.selection, weak.selection)
        self.assertIs(exact.edit, weak.edit)
        for fault in (False, True):
            self.assertIsNone(exact.applied_edit(fault))
            self.assertIs(weak.applied_edit(fault), exact.edit)
        self.assertEqual(
            {
                row["comparison"]["weakened"]
                for row in document["experiments"]
                if "comparison" in row
            },
            {False, True},
        )

    def test_booking_plan_rejects_bad_allowlists_and_pair_bindings(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            copied = Path(work) / "booking"
            shutil.copytree(NEXT_OPERATORS, copied)
            path = copied / "discovery.toml"
            original = path.read_text(encoding="utf-8")
            for before, after in (
                ("remove = true", "remove = false"),
                ("remove = 1", "remove = 2"),
                ("remove = 1", 'remove = "1"'),
                ('original = "Friday"', 'original = "Thursday"'),
                ('display = ["Friday", "No date"]', ""),
                ('site = "#status"', 'site = "#revision"'),
                ("[[discovery.comparisons]]", "[[discovery.comparisons]]\nunknown = 1"),
                ('next = "Calculate the price preview"', "next = 1"),
                ('step = "The preview uses EUR"', 'step = "Open the booking preview"'),
                ('site = "#filter"', 'site = "#filter"\nargument = 0'),
            ):
                path.write_text(original.replace(before, after, 1), encoding="utf-8")
                with self.subTest(after=after), self.assertRaises(ValueError):
                    load_project(copied, path.name, discover=True)
            path.write_text(
                original.replace('original = "blue"', 'original = "green"'),
                encoding="utf-8",
            )
            skipped = load_project(copied, path.name, discover=True).plan_data()[
                "discovery"
            ]["skipped"]
            self.assertEqual(len(skipped), 1)
            self.assertIn("declared original", skipped[0]["reason"])

    def test_pair_only_plan_uses_its_own_probe(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            copied = Path(work) / "booking"
            shutil.copytree(NEXT_OPERATORS, copied)
            path = copied / "discovery.toml"
            original = path.read_text(encoding="utf-8")
            first = original.split("\nprobe = ", 1)[0]
            pair = original.split("[[discovery.comparisons]]", 1)[-1]
            path.write_text(
                first + "\n\n[[discovery.comparisons]]" + pair, encoding="utf-8"
            )
            project = load_project(copied, path.name, discover=True)
            self.assertEqual(len(project.trials), 2)

    def test_equal_array_removals_cannot_duplicate_a_trial(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            copied = Path(work) / "booking"
            shutil.copytree(NEXT_OPERATORS, copied)
            member = copied / "application/booking.json"
            member.write_bytes(
                member.read_bytes().replace(b'"09:00","11:00"', b'"09:00","09:00"')
            )
            path = copied / "discovery.toml"
            original = path.read_text(encoding="utf-8").replace(
                '"09:00", "11:00"', '"09:00", "09:00"'
            )
            declaration = next(
                item
                for item in original.split("[[discovery.http]]")
                if '\nscenario = "Exact slot count"' in item
            )
            path.write_text(
                original
                + "\n[[discovery.http]]"
                + declaration.replace("remove = 1", "remove = 0"),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "Duplicate executed intervention"):
                load_project(copied, path.name, discover=True)

    def test_operator_example_discovers_the_exact_allowlists(self) -> None:
        project = load_project(OPERATORS, "discovery.toml", discover=True)
        self.assertEqual(len(project.trials), 15)
        self.assertEqual(project.plan_data()["discovery"]["skipped"], [])
        by_scenario = {trial.row.scenario: trial for trial in project.trials}
        self.assertEqual(by_scenario["Approval status"].probe.changed, "pending")
        self.assertIs(by_scenario["Download availability"].probe.changed, False)
        self.assertEqual(
            by_scenario["Product order"].probe.observation(True), "Premium, Basic"
        )
        indexed = by_scenario["Delivery request"].edit
        locator = by_scenario["Stock label"].edit
        assert indexed is not None and locator is not None
        self.assertEqual(
            (indexed.original, indexed.replacement), (b"Courier", b"Pickup")
        )
        self.assertEqual(
            (locator.original, locator.replacement), (b'"#stock"', b'"#reorder"')
        )
        assertions = [
            trial.edit
            for trial in project.trials
            if trial.row.scenario == "Visibility and count"
        ]
        self.assertEqual(
            {edit.replacement for edit in assertions if edit},
            {b"not_to_be_visible", b"not_to_have_count"},
        )
        self.assertEqual(
            {
                (trial.edit.target.site, trial.edit.replacement)
                for trial in project.trials
                if trial.row.scenario == "Preferences and status" and trial.edit
            },
            {
                ("#region", b"not_to_have_value"),
                ("#save", b"not_to_be_enabled"),
                ("#submit", b"not_to_be_disabled"),
                ("#digest", b"to_be_checked"),
                ("#receipt", b"not_to_contain_text"),
                ("#faq", b"not_to_have_attribute"),
                ("#close", b"not_to_have_accessible_name"),
            },
        )

    def test_invalid_operator_options_are_rejected_or_reported(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            copied = Path(work) / "operators"
            shutil.copytree(OPERATORS, copied)
            config = copied / "discovery.toml"
            original = config.read_text(encoding="utf-8")
            for before, after in (
                ("gauge_steps = false", 'gauge_steps = "false"'),
                ("swap = [0, 1]", "swap = [true, 1]"),
                ("swap = [0, 1]", "swap = [0, 0]"),
                ("swap = [0, 1]", "swap = [0, 2]"),
                ("values = [false]", 'values = ["false"]'),
                ('display = ["Available", "Unavailable"]', 'display = ["Available"]'),
                ('values = ["#reorder"]', 'values = ["#reorder", "#reorder"]'),
                ("argument = 1", "argument = false"),
            ):
                config.write_text(original.replace(before, after, 1), encoding="utf-8")
                with self.subTest(after=after), self.assertRaises(ValueError):
                    load_project(copied, config.name, discover=True)
            config.write_text(
                original.replace('original = "Courier"', 'original = "Poland"'),
                encoding="utf-8",
            )
            result = load_project(copied, config.name, discover=True).plan_data()
            self.assertEqual(len(result["experiments"]), 14)
            self.assertIn(
                "declared original", result["discovery"]["skipped"][0]["reason"]
            )

    def test_cli_discovers_executable_gauge_lines_in_tagged_spec(self) -> None:
        steps = (
            "Prepare the catalog",
            r'Set region "Łódź, Polska" and filter "50% \"sale\""',
            'Record "https://example.test/catalog?sort=price&limit=10#results"',
        )
        source = (
            "# Catalog\r\nTags: smoke, catalog\r\n\r\n"
            "Verify catalog filtering.\r\n\r\n"
            "## Results\r\nTags: sorting,\r\n regression\r\n\r\n"
            "Check the region and result address.\r\n\r\n"
            + "".join(f"* {step}\r\n" for step in steps)
        ).encode()
        with tempfile.TemporaryDirectory() as work:
            copied = Path(work) / "inventory"
            shutil.copytree(INVENTORY, copied)
            member = "specs/inventory.spec"
            (copied / member).write_bytes(source)
            config = copied / "discovery.toml"
            config.write_text(
                config.read_text(encoding="utf-8").split("playwright = [", 1)[0],
                encoding="utf-8",
            )
            output = Path(work) / "plan.json"
            self.assertEqual(
                main(
                    [
                        "plan",
                        "--discover",
                        "--project",
                        str(copied),
                        "--config",
                        config.name,
                        "--output",
                        str(output),
                    ]
                ),
                Exit.PASS,
            )
            rows = json.loads(output.read_bytes())["experiments"]
            self.assertEqual(
                [row["id"] for row in rows], sorted(row["id"] for row in rows)
            )
            self.assertEqual(
                sorted((row["member"], row["line"], row["scope"]) for row in rows),
                [(member, 13, "Results"), (member, 14, "Results")],
            )
            project = load_project(copied, config.name, discover=True)
            self.assertEqual(
                {
                    trial.edit.target.site: trial.edit.start
                    for trial in project.trials
                    if trial.edit is not None
                },
                {step: source.index(f"* {step}".encode()) for step in steps[1:]},
            )
            self.assertTrue(project.originals_intact())

    def test_folder_plan_qualifies_trials_by_spec_and_is_root_independent(self) -> None:
        project = load_project(INVENTORY, "folder-discovery.toml", discover=True)
        self.assertEqual(
            project.specs,
            ("specs/archive.spec", "specs/inventory.spec", "specs/queries/helper.spec"),
        )
        self.assertEqual(project.plan_data()["discovery"]["specs"], list(project.specs))
        self.assertEqual(len(project.trials), 8)
        self.assertEqual(
            {row["spec"] for row in project.plan_data()["experiments"]},
            set(project.specs),
        )
        primaries = [
            trial
            for trial in project.trials
            if trial.row.operator == "behavior.http.json.replace"
        ]
        self.assertEqual(
            {trial.spec for trial in primaries},
            {"specs/archive.spec", "specs/inventory.spec"},
        )
        self.assertEqual({trial.row.scenario for trial in primaries}, {"Stock count"})
        self.assertEqual(len({trial.row.id for trial in primaries}), 2)
        helper = next(
            trial for trial in project.trials if trial.row.family == "test_code"
        )
        self.assertEqual(helper.spec, "specs/queries/helper.spec")
        with tempfile.TemporaryDirectory() as work:
            copied = Path(work) / "inventory"
            shutil.copytree(INVENTORY, copied)
            self.assertEqual(
                project.plan_bytes(),
                load_project(
                    copied, "folder-discovery.toml", discover=True
                ).plan_bytes(),
            )

    def test_folder_plan_is_stale_when_a_spec_is_added(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            copied = directory / "inventory"
            shutil.copytree(INVENTORY, copied)
            plan_path = directory / "plan.json"
            output = directory / "run"
            flags = ["--project", str(copied), "--config", "folder-discovery.toml"]
            project = load_project(copied, "folder-discovery.toml", discover=True)
            self.assertEqual(
                main(["plan", *flags, "--discover", "--output", str(plan_path)]),
                Exit.PASS,
            )
            (copied / "specs/queries/extra.spec").write_bytes(
                (copied / "specs/archive.spec").read_bytes()
            )
            self.assertFalse(project.originals_intact())
            stderr = StringIO()
            with redirect_stderr(stderr):
                result = main(
                    [
                        "run",
                        *flags,
                        "--plan-file",
                        str(plan_path),
                        "--output-dir",
                        str(output),
                    ]
                )
            self.assertEqual(result, Exit.INVALID_INPUT)
            self.assertIn("The plan is stale", stderr.getvalue())
            self.assertFalse(output.exists())

    def test_folder_configuration_rejects_mixed_sources_and_cross_spec_bindings(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as work:
            copied = Path(work) / "inventory"
            shutil.copytree(INVENTORY, copied)
            config = copied / "folder-discovery.toml"
            original = config.read_text(encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "spec_dir with discovery mode"):
                load_project(copied, config.name)
            for before, after, reason in (
                (
                    'spec_dir = "specs"',
                    'spec_dir = "specs"\nspec = "specs/inventory.spec"',
                    "spec_dir with discovery mode",
                ),
                (
                    'spec_dir = "specs"',
                    'spec_dir = "../specs"',
                    "portable relative path",
                ),
                (
                    'spec = "specs/queries/helper.spec"',
                    'spec = "specs/archive.spec"',
                    "scenario in its selected spec",
                ),
                (
                    'spec = "specs/queries/helper.spec"',
                    'spec = "specs/other.spec"',
                    "scenario in its selected spec",
                ),
                (
                    'spec = "specs/inventory.spec"',
                    'spec = "../elsewhere.spec"',
                    "scenario in its selected spec",
                ),
            ):
                with self.subTest(after=after):
                    config.write_text(
                        original.replace(before, after, 1), encoding="utf-8"
                    )
                    with self.assertRaisesRegex(ValueError, reason):
                        load_project(copied, config.name, discover=True)

    def test_http_discovery_expands_only_configured_fields_and_values(self) -> None:
        project = load_project(INVENTORY, "http-discovery.toml", discover=True)
        self.assertEqual(
            {
                (trial.row.scenario, trial.probe.field, trial.probe.changed)
                for trial in project.trials
            },
            {
                ("Stock count", "stock", 0),
                ("Stock count", "stock", 12),
                ("Stock status", "stock", 12),
            },
        )
        self.assertEqual(project.plan_data()["discovery"]["skipped"], [])
        for trial in project.trials:
            self.assertEqual(trial.row.operator, "behavior.http.json.replace")
            self.assertIsNone(trial.edit)
            if trial.row.scenario == "Stock count":
                assert trial.oracle is not None
                self.assertEqual(
                    trial.oracle.failure,
                    f"Expected stock 7, observed {trial.probe.changed}",
                )
        self.assertEqual(
            {row["replacement"] for row in project.plan_data()["experiments"]}, {0, 12}
        )

    def test_http_discovery_rejects_bad_allowlists(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            copied = Path(work) / "inventory"
            shutil.copytree(INVENTORY, copied)
            config = copied / "http-discovery.toml"
            original = config.read_text(encoding="utf-8")
            for before, after, reason in (
                ("[0, 12]", "[]", "distinct integers"),
                ("[0, 12]", "[12, 12]", "distinct integers"),
                ("[0, 12]", "[true]", "distinct integers"),
                ("[0, 12]", "[7]", "distinct safe integers"),
                ("[0, 12]", "[9007199254740992]", "distinct safe integers"),
                (
                    "Expected stock 7, observed {changed}",
                    "x" * 513,
                    "Invalid declared Gauge oracle",
                ),
                (
                    'field = "stock"',
                    'field = "unknown"',
                    "disagrees with the declared original",
                ),
                (
                    'field = "stock"',
                    'field = "stock"\npath = "/different"',
                    "Declare one HTTP field",
                ),
                (
                    'failure = "Expected stock 7, observed {changed}"',
                    "failure = false",
                    "exact oracle failure",
                ),
            ):
                with self.subTest(after=after):
                    config.write_text(
                        original.replace(before, after, 1), encoding="utf-8"
                    )
                    with self.assertRaisesRegex(ValueError, reason):
                        load_project(copied, "http-discovery.toml", discover=True)

    def test_discovery_requires_opt_in_and_respects_the_plan_limit(self) -> None:
        with self.assertRaisesRegex(ValueError, r"needs a \[discovery\] table"):
            load_project(INVENTORY, "campaign.toml", discover=True)
        with (
            patch("mutant.project.MAX_PLANNED", 4),
            self.assertRaisesRegex(ValueError, "Discovery exceeds the plan limit"),
        ):
            load_project(INVENTORY, "discovery.toml", discover=True)

    def test_inventory_sites_and_ids_are_independent_of_checkout_path(self) -> None:
        project = load_project(INVENTORY, "discovery.toml", discover=True)
        edits = set()
        for trial in project.trials:
            self.assertIsNone(trial.unsupported)
            edit = trial.edit
            assert edit is not None
            edits.add((trial.row.scenario, trial.row.operator, edit.target.site))
        self.assertEqual(
            edits,
            {
                (
                    "Stock count",
                    "gauge.step.remove",
                    "Confirm the inventory is visible",
                ),
                ("Stock count", "gauge.step.remove", 'Stock count is "7"'),
                ("Stock status", "gauge.step.remove", 'Stock status is "ready"'),
                ("Reorder level", "gauge.step.remove", 'Reorder level is "3"'),
                ("Stock helper", "python.pw.assert.invert", "#stock"),
            },
        )
        skipped = project.plan_data()["discovery"]["skipped"]
        self.assertEqual(len(skipped), 1)
        self.assertEqual(skipped[0]["scenario"], "Stock helper")
        self.assertIn("reserved for setup", skipped[0]["reason"])
        self.assertTrue(project.originals_intact())
        with tempfile.TemporaryDirectory() as work:
            copied = Path(work) / "inventory"
            shutil.copytree(INVENTORY, copied)
            self.assertEqual(
                project.plan_bytes(),
                load_project(copied, "discovery.toml", discover=True).plan_bytes(),
            )

    def test_ambiguity_and_helpers_outside_the_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            copied = Path(work) / "inventory"
            shutil.copytree(INVENTORY, copied)
            spec = copied / "specs/inventory.spec"
            spec.write_text(
                spec.read_text(encoding="utf-8").replace(
                    '* Stock count is "7"', '* Stock count is "7"\n* Stock count is "7"'
                ),
                encoding="utf-8",
            )
            helper = copied / "step_impl/stock_helper.py"
            with helper.open("a", encoding="utf-8") as source:
                source.write(
                    '    expect(page.locator("#stock")).not_to_have_text("8")\n'
                )
            project = load_project(copied, "discovery.toml", discover=True)
            self.assertEqual(len(project.trials), 2)
            skipped = project.plan_data()["discovery"]["skipped"]
            self.assertIn("duplicate step text", skipped[0]["reason"])
            self.assertIn("one exact occurrence", skipped[-1]["reason"])
            self.assertEqual(skipped[-1]["member"], "step_impl/stock_helper.py")
            spec.write_text(
                "# Inventory\n\n## Stock helper\n* Exercise the inventory page helper\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                ValueError, "no eligible mutations.*one exact occurrence"
            ):
                load_project(copied, "discovery.toml", discover=True)
            config = copied / "discovery.toml"
            config.write_text(
                config.read_text(encoding="utf-8").replace(
                    'member = "step_impl/stock_helper.py"', 'member = "../foreign.py"'
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                ValueError, "declared scenario and step source"
            ):
                load_project(copied, "discovery.toml", discover=True)

    def test_cli_rejects_tampered_discovery_before_execution(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            plan_path = directory / "plan.json"
            output = directory / "run"
            base = ["--project", str(INVENTORY), "--config", "discovery.toml"]
            self.assertEqual(
                main(["plan", *base, "--discover", "--output", str(plan_path)]),
                Exit.PASS,
            )
            document = json.loads(plan_path.read_bytes())
            self.assertEqual(len(document["experiments"]), 5)
            document["experiments"][0]["line"] += 1
            plan_path.write_bytes((json.dumps(document, indent=2) + "\n").encode())
            stderr = StringIO()
            with redirect_stderr(stderr):
                result = main(
                    [
                        "run",
                        *base,
                        "--plan-file",
                        str(plan_path),
                        "--output-dir",
                        str(output),
                    ]
                )
            self.assertEqual(result, Exit.INVALID_INPUT)
            self.assertIn("The plan is stale", stderr.getvalue())
            self.assertFalse(output.exists())


class ProjectTests(unittest.TestCase):
    def test_oracle_identity_shape_rejects_ambiguous_values(self) -> None:
        original = Oracle(
            "Stock count is 7", "step_impl/inventory.py", "stock_count", "Mismatch"
        )
        for invalid in (
            {"step": ""},
            {"step": "x" * 161},
            {"step": "line\nline"},
            {"step": 7},
            {"member": "elsewhere/inventory.py"},
            {"member": 7},
            {"function": "bad name"},
            {"function": "7"},
            {"function": 7},
            {"failure": ""},
            {"failure": "x" * 513},
            {"failure": "line\nline"},
            {"failure": 7},
        ):
            with (
                self.subTest(invalid=invalid),
                self.assertRaisesRegex(ValueError, "Invalid declared Gauge oracle"),
            ):
                replace(original, **invalid)
        edge = Oracle("x" * 160, "step_impl/name_42.py", "check_42", "m" * 512)
        self.assertEqual(len(edge.step), 160)

    def test_site_proposal_checks_valid_literal_and_registered_version(self) -> None:
        registry = OperatorRegistry()
        for invalid in ("", "a" * 121, 3):
            name = f"inventory.invalid_{len(registry.versions())}"
            registry.register(
                ArgumentOperator(name, 1, lambda current: cast(str, invalid))
            )
            with (
                self.subTest(invalid=invalid),
                self.assertRaisesRegex(UnsupportedTestware, "invalid alternative"),
            ):
                registry.gauge_target(
                    name, "specs/inventory.spec", "Stock count", 'Stock count "7"'
                )
        registry.register(
            ArgumentOperator("inventory.bump", 2, lambda text: str(int(text) + 1))
        )
        self.assertEqual(registry.versions()["inventory.bump"], 2)
        for step in ("Stock count is 7", 'Stock count "7" or "8"'):
            with (
                self.subTest(step=step),
                self.assertRaisesRegex(UnsupportedTestware, "one literal"),
            ):
                registry.gauge_target(
                    "inventory.bump", "specs/inventory.spec", "Stock count", step
                )
        with self.assertRaisesRegex(ValueError, "Unknown operator"):
            registry.gauge_target(
                "inventory.missing", "specs/inventory.spec", "Stock count", 'Stock "7"'
            )

    def test_plan_exposes_stable_identity_selected_site_and_unsupported_reason(
        self,
    ) -> None:
        project = load_project(INVENTORY, "campaign.toml")
        planned = project.plan_data()
        self.assertEqual(set(planned), {"schema_version", "fingerprint", "experiments"})
        self.assertEqual(planned["schema_version"], 1)
        self.assertEqual(planned["fingerprint"], project.fingerprint)
        identifiers = [row["id"] for row in planned["experiments"]]
        self.assertEqual(identifiers, sorted(identifiers))
        for item, trial in zip(planned["experiments"], project.trials, strict=True):
            self.assertEqual(
                set(item),
                {"id", "family", "operator", "scenario", "edit", "unsupported"},
            )
            self.assertEqual(item["operator"], trial.row.operator)
            self.assertEqual(item["scenario"], trial.selection.name)
            self.assertIsNone(item["unsupported"])
            if trial.row.family == "behavior":
                self.assertIsNone(item["edit"])
                self.assertEqual(trial.mutant_selection, trial.selection)
            else:
                self.assertIsNotNone(trial.edit)
                self.assertRegex(item["edit"], r"^[a-f0-9]{64}$")
        self.assertEqual(
            canonical_id({"b": "x", "a": [2, "é"]}),
            hashlib.sha256(b'{"a":[2,"\\u00e9"],"b":"x"}').hexdigest(),
        )
        with self.assertRaises(ValueError):
            canonical_id(float("nan"))

    def test_missing_or_changed_sources_and_non_applicable_site_use_distinct_outcomes(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as work:
            copied = Path(work) / "inventory"
            shutil.copytree(INVENTORY, copied)
            config = copied / "campaign.toml"
            text = config.read_text(encoding="utf-8")
            config.write_text(
                text.replace('site = "#stock"', 'site = "#missing"'), encoding="utf-8"
            )
            project = load_project(copied, "campaign.toml")
            unsupported = [
                row for row in project.plan_data()["experiments"] if row["unsupported"]
            ]
            self.assertEqual(len(unsupported), 1)
            self.assertEqual(unsupported[0]["operator"], "python.pw.assert.invert")
            self.assertEqual(
                unsupported[0]["unsupported"],
                "Playwright site must select one exact occurrence",
            )
            self.assertIsNone(unsupported[0]["edit"])
            config.write_text(text, encoding="utf-8")
            self.assertFalse(project.originals_intact())

    def test_exact_input_failure_diagnostics(self) -> None:
        cases = (
            (
                'path = "/api/inventory"',
                'path = "/api/inventory"\nextra = true',
                "HTML bytes, response bytes and one path",
            ),
            ("[limits]", "[limits]\nunknown = 3", "Malformed campaign configuration"),
            (
                'member = "step_impl/stock_helper.py"',
                'member = "step_impl/other.py"',
                "outside the selected source",
            ),
            (
                'function = "stock_count"',
                'function = "alternate"',
                "unique source assertion",
            ),
            (
                "step = 'Stock count is \"7\"'",
                'step = "Unrelated step"',
                "absent from the source snapshot",
            ),
            (
                'operator = "behavior.http.json.replace"',
                'operator = "behavior.http.json.replace"\nextra = true',
                "explicit assertion relationship",
            ),
            (
                'operator = "gauge.arg.replace"',
                'operator = "gauge.arg.replace"\nextra = true',
                "outside the selected source",
            ),
            (
                'spec = "specs/inventory.spec"',
                'spec = "specs/inventory.specx"',
                "explicitly listed Python step files",
            ),
        )
        with tempfile.TemporaryDirectory() as work:
            copied = Path(work) / "inventory"
            shutil.copytree(INVENTORY, copied)
            config = copied / "campaign.toml"
            text = config.read_text(encoding="utf-8")
            for before, after, reason in cases:
                with self.subTest(after=after):
                    rewritten = text.replace(before, after, 1)
                    self.assertNotEqual(rewritten, text)
                    config.write_text(rewritten, encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, reason):
                        load_project(copied, "campaign.toml")
            duplicate = text.split("[[experiments]]")[-1]
            config.write_text(text + "\n[[experiments]]" + duplicate, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate campaign experiment"):
                load_project(copied, "campaign.toml")
            config.write_text(text.split("[[experiments]]")[0], encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Malformed campaign configuration"):
                load_project(copied, "campaign.toml")
            config.write_text(text, encoding="utf-8")
            (copied / "manifest.json").write_text(
                '{"Language":"js","Plugins":[]}', encoding="utf-8"
            )
            with self.assertRaisesRegex(ValueError, "explicit Python Gauge manifest"):
                load_project(copied, "campaign.toml")
            (copied / "manifest.json").write_bytes(
                (INVENTORY / "manifest.json").read_bytes()
            )
            (copied / "application/index.html").write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "HTML fixture exceeds"):
                load_project(copied, "campaign.toml")

    def test_independent_project_roots_and_changed_source(self) -> None:
        original = load_project(INVENTORY, "campaign.toml")
        with tempfile.TemporaryDirectory() as work:
            copied = Path(work) / "inventory"
            shutil.copytree(INVENTORY, copied)
            self.assertEqual(
                original.plan_bytes(),
                load_project(copied, "campaign.toml").plan_bytes(),
            )
            source = copied / "application/inventory.json"
            source.write_bytes(source.read_bytes() + b"\n")
            self.assertNotEqual(
                original.fingerprint, load_project(copied, "campaign.toml").fingerprint
            )
            self.assertTrue(original.originals_intact())

    def test_plan_changes_with_python_toolchain(self) -> None:
        self.assertEqual(VERSIONS["python"], platform.python_version())
        files = {
            name: hashlib.sha256((INVENTORY / name).read_bytes()).hexdigest()
            for name in (
                "campaign.toml",
                "manifest.json",
                "application/index.html",
                "application/inventory.json",
                "specs/inventory.spec",
                "step_impl/__init__.py",
                "step_impl/inventory.py",
                "step_impl/stock_helper.py",
            )
        }
        trial_ids: dict[str, set[str]] = {}
        for version in ("3.12.4", "3.13.17"):
            with (
                self.subTest(version=version),
                patch.dict(VERSIONS, {"python": version}),
            ):
                expected = canonical_id(
                    {
                        "files": files,
                        "versions": VERSIONS,
                        "extensions": {},
                        "schema": 1,
                    }
                )
                project = load_project(INVENTORY, "campaign.toml")
                self.assertEqual(project.plan_data()["fingerprint"], expected)
                trial_ids[version] = {trial.row.id for trial in project.trials}
        self.assertTrue(trial_ids["3.12.4"].isdisjoint(trial_ids["3.13.17"]))

    def test_duplicates_cannot_inflate_the_family_denominator(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            copied = Path(work) / "inventory"
            shutil.copytree(INVENTORY, copied)
            config = copied / "campaign.toml"
            source = config.read_text(encoding="utf-8")
            duplicate = source.split("[[experiments]]")[-2].replace(
                "changed = 12", "changed = 11"
            )
            config.write_text(
                source + "\n[[experiments]]" + duplicate, encoding="utf-8"
            )
            with self.assertRaisesRegex(ValueError, "Duplicate executed intervention"):
                load_project(copied, "campaign.toml")

    def test_config_accepted_and_rejected_before_runner_access(self) -> None:
        for before, after in (
            ("schema_version = 1", "schema_version = true"),
            ("schema_version = 1", "schema_version = 1\nunknown = 9"),
            ('"step_impl/__init__.py", ', ""),
            ('"specs/inventory.spec"', '"../inventory.spec"'),
            ('"application/index.html"', '"application/inventory.json"'),
            ('"/api/inventory"', '"http://127.0.0.1:99/api/inventory"'),
            ('field = "stock"', 'field = ["stock"]'),
            ('function = "stock_count"', 'function = "absent"'),
            ('function = "stock_count"', 'function = "stock_count", line = 1'),
            ('operator = "behavior.http.json.replace"', 'operator = "unknown"'),
            ('member = "specs/inventory.spec"', 'member = "manifest.json"'),
        ):
            with self.subTest(after=after), tempfile.TemporaryDirectory() as work:
                copied = Path(work) / "inventory"
                shutil.copytree(INVENTORY, copied)
                config = copied / "campaign.toml"
                text = config.read_text(encoding="utf-8")
                config.write_text(text.replace(before, after, 1), encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_project(copied, "campaign.toml")

    def test_oracle_requires_one_unique_assertion_statement(self) -> None:
        oracle = Oracle(
            "Stock count is 7", "step_impl/inventory.py", "stock_count", "Mismatch"
        )
        self.assertEqual(
            oracle.locate(b"def stock_count():\n    assert False\n").line, 2
        )
        with self.assertRaisesRegex(ValueError, "unique source"):
            oracle.locate(b"def stock_count():\n    assert True\n    assert False\n")

    def test_independent_extension_materializes_one_supported_change(self) -> None:
        extension = ArgumentOperator(
            "inventory.increment", 1, lambda current: str(int(current) + 1)
        )
        registry = OperatorRegistry()
        registry.register(extension)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            registry.register(extension)
        for bad_id, bad_version in (
            ("bad", 1),
            ("gauge.arg.replace", 1),
            ("inventory.increment", True),
        ):
            with self.subTest(bad_id=bad_id), self.assertRaises(ValueError):
                ArgumentOperator(bad_id, bad_version, extension.replace)
        project = load_project(INVENTORY, "extension.toml", extensions=registry)
        (trial,) = project.trials
        edit = trial.edit
        self.assertIsNotNone(edit)
        if edit is None:
            self.fail("No extension edit")
        original = project.files[project.spec]
        self.assertEqual(
            apply(edit, original),
            original.replace(b'Stock count is "7"', b'Stock count is "8"'),
        )
        self.assertEqual(trial.row.operator, extension.id)
        self.assertTrue(project.originals_intact())
        with self.assertRaises(ValueError):
            load_project(INVENTORY, "extension.toml")
        invalid = OperatorRegistry()
        invalid.register(ArgumentOperator("inventory.invalid", 1, lambda raw: ""))
        with self.assertRaises(UnsupportedTestware):
            invalid.gauge_target(
                "inventory.invalid", project.spec, "Stock count", 'Stock count is "7"'
            )


class ProbeTests(unittest.TestCase):
    def test_typed_replacements_preserve_untargeted_values(self) -> None:
        source = b'{"status":"approved","flag":true,"rows":[{"id":1},{"id":2}],"n":0}'
        probes = (
            Probe("status", "#status", "approved", "pending"),
            Probe("flag", "#flag", True, False),
            Probe(
                "rows",
                "#order",
                [{"id": 1}, {"id": 2}],
                [{"id": 2}, {"id": 1}],
                ["1, 2", "2, 1"],
            ),
        )
        for probe in probes:
            with self.subTest(field=probe.field):
                original = strict_object(source)
                variant = strict_object(probe.replacement(source))
                self.assertEqual(variant.pop(probe.field), probe.changed)
                original.pop(probe.field)
                self.assertEqual(variant, original)
        self.assertEqual(probes[1].observation(False), "true")
        self.assertEqual(probes[1].observation(True), "false")
        self.assertEqual(probes[2].observation(False), "1, 2")
        self.assertEqual(probes[2].observation(True), "2, 1")
        with self.assertRaisesRegex(ValueError, "Negative zero"):
            probes[0].replacement(source.replace(b'"n":0', b'"n":-0'))
        with self.assertRaisesRegex(ValueError, "declared original"):
            probes[1].replacement(source.replace(b"true", b"1"))

    def test_array_swap_rejects_changed_items_and_missing_observations(self) -> None:
        original = [1, 2, 3]
        for changed in ([1, 2], [1, 2, 3], [2, 3, 1], [False, 1, 3]):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                Probe("items", "#order", original, changed, ["old", "new"])
        with self.assertRaisesRegex(ValueError, "requires two rendered order"):
            Probe("items", "#order", original, [2, 1, 3])
        with self.assertRaisesRegex(ValueError, "distinct bounded rendered"):
            Probe("items", "#order", original, [2, 1, 3], ["same", "same"])

    def test_array_swap_keeps_field_order_inside_items(self) -> None:
        probe = Probe(
            "items",
            "#order",
            [{"a": 1, "b": 2}, {"a": 3, "b": 4}],
            [{"a": 3, "b": 4}, {"a": 1, "b": 2}],
            ["first", "second"],
        )
        self.assertEqual(
            probe.replacement(b'{"items":[{"b":2,"a":1},{"b":4,"a":3}]}'),
            b'{"items":[{"b":4,"a":3},{"b":2,"a":1}]}\n',
        )

    def test_strict_json_contract_preserves_normal_payload_and_explains_rejection(
        self,
    ) -> None:
        for document, reason in (
            (b"", "Malformed or oversized JSON response"),
            (b"\xff", "Malformed JSON response"),
            (b"[]", "must be a JSON object"),
            (b'{"outer":{"x":1,"x":2}}', "Duplicate JSON field"),
            (b'{"stock":NaN}', "Non-finite JSON value"),
        ):
            with (
                self.subTest(reason=reason),
                self.assertRaisesRegex(ValueError, reason),
            ):
                strict_object(document)
        probe = Probe("stock", "#stock", 7, 12)
        self.assertEqual(
            probe.replacement('{"stock":7,"name":"é","fresh":true}'.encode()),
            '{"stock":12,"name":"é","fresh":true}\n'.encode(),
        )
        self.assertEqual(
            Probe("F" * 64, "#a" + "0" * 79, -(2**53 - 1), 2**53 - 1).changed, 2**53 - 1
        )
        for field, locator in (
            ("x" * 65, "#ok"),
            ("-bad", "#ok"),
            ("x", "#a" + "1" * 80),
            ("x", "#1"),
        ):
            with (
                self.subTest(field=field, locator=locator),
                self.assertRaisesRegex(ValueError, "distinct safe integers"),
            ):
                Probe(field, locator, 0, 1)

    def test_probe_rejects_an_oversized_changed_representation(self) -> None:
        body = (
            b'{"a":0,"padding":"'
            + b"x" * (65_536 - len(b'{"a":0,"padding":""}'))
            + b'"}'
        )
        self.assertEqual(len(body), 65_536)
        with self.assertRaisesRegex(ValueError, "changed body exceeds"):
            Probe("a", "#a", 0, 100).replacement(body)
        self.assertEqual(
            strict_object('{"outer":{"number":4},"space":"é"}'.encode()),
            {"outer": {"number": 4}, "space": "é"},
        )

    def test_response_replaces_only_the_declared_integer(self) -> None:
        probe = Probe("stock", "#stock", 7, 12)
        self.assertEqual(
            probe.replacement(b'{"stock":7,"restock":3}'), b'{"stock":12,"restock":3}\n'
        )
        for source in (
            b'{"stock":true}',
            b'{"stock":7.0}',
            b'{"stock":8}',
            b'{"stock":7,"stock":7}',
            b'{"stock":7,"other":NaN}',
            b'{"stock":7,"other":1e9999}',
            b"[]",
            b"\xff",
            b"",
            b"[",
        ):
            with self.subTest(source=source), self.assertRaises(ValueError):
                probe.replacement(source)
        for field, locator, old, new in (
            ("x", "#x", True, 2),
            ("x", "div", 1, 2),
            ("x", "#x", 1, 1),
            ("x", "#x", 1, 2**53),
            ("a/b", "#x", 1, 2),
        ):
            with (
                self.subTest(field=field, locator=locator, changed=new),
                self.assertRaises(ValueError),
            ):
                Probe(field, locator, old, new)
        with self.assertRaises(ValueError):
            strict_object(b"{" * 65_537)

    def test_addresses_require_canonical_loopback_and_exact_path(self) -> None:
        self.assertEqual(
            loopback_origin("http://127.0.0.1:32000"), "http://127.0.0.1:32000"
        )
        for origin in (
            "http://127.0.0.1",
            "http://localhost:32000",
            "http://127.0.0.1:32000/",
            "http://127.0.0.1:32000@localhost",
            "https://127.0.0.1:32000",
        ):
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                loopback_origin(origin)
        self.assertEqual(fixture_path("/api/inventory"), "/api/inventory")
        self.assertEqual(fixture_path("/API-v2/Inventory_42"), "/API-v2/Inventory_42")
        for path in (
            "/",
            "//api/inventory",
            "/api/../inventory",
            "/api?item=1",
            "/api/%2f",
            "api/inventory",
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                fixture_path(path)
