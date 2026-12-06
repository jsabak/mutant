"""Independent fixtures for report denominators and safe serialization."""

import json
import unittest
from dataclasses import replace
from html.parser import HTMLParser
from typing import cast

from mutant.classifier import (
    Activation,
    Attribution,
    Baseline,
    Evidence,
    PlanValidity,
    ReportStatus,
    RunOutcome,
)
from mutant.report import (
    REPORT_LIMIT,
    ComparisonArm,
    Entry,
    Family,
    Report,
    Stop,
    comparison_ids,
    load_report,
    render_html,
)

PASS = Evidence(
    plan=PlanValidity.VALID,
    baseline=Baseline.PASS,
    report=ReportStatus.COMPLETE,
    activation=Activation.ACTIVATED,
    outcome=RunOutcome.PASS,
    attribution=Attribution.NONE,
)
DETECTED = replace(
    PASS, outcome=RunOutcome.ASSERTION_FAIL, attribution=Attribution.TARGET_ASSERTION
)
NOT_EXERCISED = replace(PASS, activation=Activation.NOT_ACTIVATED)
TIMEOUT = replace(
    PASS,
    report=ReportStatus.INCOMPLETE,
    outcome=RunOutcome.TIMEOUT,
    activation=Activation.UNKNOWN,
    attribution=Attribution.EXECUTION_ONLY,
)
UNSUPPORTED = replace(PASS, plan=PlanValidity.UNSUPPORTED, baseline=Baseline.NOT_RUN)
INJECTION = '<script>alert("unsafe")</script> & "quotes"'


def _entry(
    i: int, evidence: Evidence | None, family: Family = Family.BEHAVIOR
) -> Entry:
    return Entry(f"{i:064x}", family, "fixture.edit", INJECTION, evidence)


def report_fixture() -> Report:
    return Report(
        "5" * 64,
        (
            _entry(0, DETECTED),
            _entry(1, PASS),
            _entry(2, NOT_EXERCISED),
            _entry(3, TIMEOUT),
            _entry(4, UNSUPPORTED, Family.SPEC),
            _entry(5, PASS, Family.TEST_CODE),
        ),
    )


class ReportTests(unittest.TestCase):
    def test_comparison_uses_two_linked_verdicts_outside_behavior_rates(self) -> None:
        exact_id = "1" * 64
        pair_id, weak_id = comparison_ids(exact_id)
        operator = "python.pw.assert.weaken"
        exact = Entry(
            exact_id,
            Family.BEHAVIOR,
            operator,
            INJECTION,
            DETECTED,
            ComparisonArm(pair_id, False),
        )
        weak = Entry(
            weak_id,
            Family.BEHAVIOR,
            operator,
            INJECTION,
            PASS,
            ComparisonArm(pair_id, True),
        )
        for left, right, outcome in (
            (DETECTED, PASS, "DETECTION_LOST"),
            (DETECTED, DETECTED, "BOTH_DETECTED"),
            (PASS, PASS, "BOTH_SURVIVED"),
            (PASS, DETECTED, "INCONCLUSIVE"),
            (DETECTED, TIMEOUT, "INCONCLUSIVE"),
            (None, PASS, "PENDING"),
            (DETECTED, None, "PENDING"),
        ):
            with self.subTest(outcome=outcome, left=left, right=right):
                entries = (
                    replace(weak, evidence=right),
                    _entry(0, PASS),
                    replace(exact, evidence=left),
                )
                report = Report(
                    "f" * 64, entries, Stop.LIMIT if None in (left, right) else None
                )
                self.assertEqual(report.data()["families"]["behavior"]["planned"], 1)
                self.assertEqual(
                    report.data()["comparisons"],
                    [
                        {
                            "id": pair_id,
                            "scenario": INJECTION,
                            "exact": exact_id,
                            "weakened": weak_id,
                            "outcome": outcome,
                        }
                    ],
                )
                self.assertEqual(load_report(report.json().encode()), report)
                self.assertIn(outcome, render_html(report))
                self.assertNotIn("<script>", render_html(report))
        report = Report("f" * 64, (weak, exact))
        self.assertEqual(report.data()["families"], {})
        for bad in (
            (exact,),
            (exact, replace(weak, scenario="Different scenario")),
            (exact, replace(weak, id="4" * 64)),
            (exact, replace(weak, comparison=ComparisonArm(pair_id, False))),
            (exact, replace(weak, comparison=ComparisonArm("0" * 64, True))),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                Report("f" * 64, bad)
        for options in (
            {"comparison": None},
            {"family": Family.TEST_CODE},
            {"operator": "fixture.edit"},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                replace(exact, **options)
        with self.assertRaises(ValueError):
            ComparisonArm(pair_id, cast(bool, 1))
        wire = report.data()
        wire["comparisons"][0]["outcome"] = "BOTH_DETECTED"
        with self.assertRaisesRegex(ValueError, "contradicts"):
            load_report(json.dumps(wire).encode())

    def test_empty_report_has_a_stable_accessible_document(self) -> None:
        report = Report("a" * 64, ())
        html = render_html(report)
        expected = (
            '<!doctype html>\n<html lang="en"><meta charset="utf-8"><title>MUTANT report</title>\n'
            "<h1>MUTANT report</h1>\n<p>COMPLETE</p><p>Plan fingerprint <code>"
            + "a"
            * 64
            + "</code></p>\n<h2>Results by experiment family</h2>\n<h2>Experiments</h2><table>\n"
            "<thead><tr><th>Family</th><th>Operator</th><th>Scenario</th><th>ID</th>"
            "<th>Verdict</th><th>Reason</th></tr></thead><tbody>\n</tbody></table></html>\n"
        )
        self.assertEqual(html, expected)
        self.assertEqual(report.data()["families"], {})
        self.assertEqual(report.data()["entries"], [])
        self.assertEqual(load_report(report.json().encode()), report)

    def test_invalid_identity_family_row_and_stop_are_eagerly_rejected(self) -> None:
        sample = _entry(0, PASS)
        for field in (
            {"id": "0" * 63},
            {"id": "g" * 64},
            {"family": "behavior"},
            {"operator": "News"},
            {"operator": "a" * 81},
            {"scenario": " "},
            {"scenario": "text\nline"},
            {"scenario": "a" * 161},
            {"evidence": False},
        ):
            with (
                self.subTest(field=field),
                self.assertRaisesRegex(ValueError, "Invalid experiment entry"),
            ):
                replace(sample, **field)
        for options in (
            {"fingerprint": "a" * 65},
            {"entries": (sample, sample)},
            {"entries": [sample]},
            {"stop": Stop.TIME},
            {"stop": "TIME_BUDGET"},
            {"entries": ("not a row",)},
        ):
            with (
                self.subTest(options=options),
                self.assertRaisesRegex(ValueError, "contradictory campaign"),
            ):
                replace(Report("a" * 64, (sample,)), **options)

    def test_report_sums_and_safe_cells_come_from_evidence(self) -> None:
        report = report_fixture()
        data = report.data()
        html = render_html(report)
        self.assertEqual(
            set(data),
            {"schema_version", "fingerprint", "status", "stop", "families", "entries"},
        )
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(data["fingerprint"], "5" * 64)
        self.assertEqual(data["entries"][0]["operator"], "fixture.edit")
        self.assertEqual(data["entries"][0]["scenario"], INJECTION)
        self.assertEqual(
            data["entries"][0]["verdict"]["reason"], "ATTRIBUTED_ASSERTION"
        )
        self.assertIn(
            "<h3>behavior</h3><p>Conditional detection rate 50.0% (1/2).</p>"
            "<p>Activation coverage 50.0%. Conclusive coverage 50.0%.</p>"
            "<dl><dt>planned</dt><dd>4</dd><dt>eligible</dt><dd>4</dd>"
            "<dt>activated</dt><dd>2</dd><dt>conclusive</dt><dd>2</dd>"
            "<dt>excluded</dt><dd>2</dd><dt>pending</dt><dd>0</dd></dl>",
            html,
        )
        self.assertIn(
            "<td>&lt;script&gt;alert(&quot;unsafe&quot;)&lt;/script&gt; &amp; &quot;quotes&quot;</td>"
            f"<td>{'0' * 64}</td><td>DETECTED</td><td>ATTRIBUTED_ASSERTION</td>",
            html,
        )

    def test_denominators_reconcile_with_exclusions_and_no_blended_score(self) -> None:
        raw = json.loads(report_fixture().json().encode())
        self.assertEqual(raw["status"], "COMPLETE")
        behavior = raw["families"]["behavior"]
        self.assertEqual(behavior["planned"], 4)
        self.assertEqual(behavior["eligible"], 4)
        self.assertEqual(behavior["activated"], 2)
        self.assertEqual(behavior["conclusive"], 2)
        self.assertEqual(behavior["excluded"], 2)
        self.assertEqual(behavior["detection_rate"], 0.5)
        self.assertEqual(behavior["activation_coverage"], 0.5)
        self.assertEqual(behavior["conclusive_coverage"], 0.5)
        self.assertEqual(sum(behavior["dispositions"].values()), 4)
        self.assertEqual(behavior["dispositions"]["SURVIVED"], 1)
        self.assertEqual(behavior["dispositions"]["NOT_EXERCISED"], 1)
        self.assertEqual(behavior["dispositions"]["INCONCLUSIVE"], 1)
        self.assertEqual(raw["families"]["spec"]["eligible"], 0)
        self.assertEqual(raw["families"]["spec"]["activated"], 0)
        self.assertIsNone(raw["families"]["spec"]["detection_rate"])
        self.assertEqual(raw["families"]["test_code"]["detection_rate"], 0)
        self.assertNotIn("detection_rate", raw)

    def test_read_back_validates_evidence_and_rejects_serialized_tampering(
        self,
    ) -> None:
        report = report_fixture()
        self.assertEqual(load_report(report.json().encode()), report)
        for field in ("version", "verdict", "counts", "type", "extra"):
            wire = json.loads(report.json())
            match field:
                case "version":
                    wire["schema_version"] = 2
                case "verdict":
                    wire["entries"][0]["verdict"]["disposition"] = "SURVIVED"
                case "counts":
                    wire["families"]["behavior"]["conclusive"] = 4
                case "type":
                    wire["entries"][0]["evidence"]["causal_execution_break"] = 0
                case "extra":
                    wire["entries"][0]["unexpected"] = True
            with self.subTest(field=field), self.assertRaises(ValueError):
                load_report(json.dumps(wire).encode())
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            load_report(b'{"entries":[],"entries":[]}')
        with self.assertRaisesRegex(ValueError, "read limit"):
            load_report(b" " * (REPORT_LIMIT + 1))

    def test_html_contains_the_json_results_and_escapes_all_scenario_text(self) -> None:
        class Tags(HTMLParser):
            def __init__(self) -> None:
                super().__init__()
                self.tags: list[str] = []
                self.text: list[str] = []

            def handle_starttag(
                self, tag: str, attrs: list[tuple[str, str | None]]
            ) -> None:
                self.tags.append(tag)

            def handle_data(self, data: str) -> None:
                self.text.append(data)

        report = report_fixture()
        html = render_html(report)
        parser = Tags()
        parser.feed(html)
        self.assertNotIn("script", parser.tags)
        self.assertIn(INJECTION, parser.text)
        self.assertIn("Conditional detection rate 50.0% (1/2).", parser.text)
        self.assertIn("Conditional detection rate N/A (0/0).", parser.text)
        for entry in report.data()["entries"]:
            self.assertIn(entry["id"], parser.text)
            self.assertIn(entry["verdict"]["disposition"], parser.text)

    def test_pending_rows_require_their_stop_reason_and_do_not_vanish(self) -> None:
        report = Report("f" * 64, (_entry(0, PASS), _entry(1, None)), Stop.CANCEL)
        data = report.data()
        self.assertEqual(data["status"], "INCOMPLETE")
        self.assertEqual(data["families"]["behavior"]["pending"], 1)
        self.assertEqual(data["families"]["behavior"]["planned"], 2)
        self.assertEqual(data["families"]["behavior"]["conclusive_coverage"], 0.5)
        self.assertEqual(load_report(report.json().encode()), report)
        self.assertIn("PENDING", render_html(report))
        with self.assertRaises(ValueError):
            replace(report, stop=None)
        with self.assertRaises(ValueError):
            replace(report, entries=report.entries * 2)
