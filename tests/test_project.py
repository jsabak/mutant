"""Verify the synthetic project plan and the bounded extension contract."""

import hashlib
import shutil
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from typing import cast

from mutant.extensions import ArgumentOperator, OperatorRegistry
from mutant.identity import canonical_id
from mutant.probe import Probe, fixture_path, loopback_origin, strict_object
from mutant.project import Oracle, load_project
from mutant.testware import UnsupportedTestware, apply

INVENTORY = Path(__file__).resolve().parents[1] / "examples/inventory"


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
