"""Reproduce the reviewed failure-attribution counterexamples."""

import hashlib
import json
import unittest
from pathlib import Path

from test_project import INVENTORY

from mutant.checkout_evidence import Capture
from mutant.classifier import Activation, Attribution, ReportStatus, RunOutcome
from mutant.native import NativeRunner
from mutant.project import VERSIONS, load_project


class NativeEvidenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project = load_project(INVENTORY, "campaign.toml")
        self.trial = next(
            trial
            for trial in self.project.trials
            if trial.row.scenario == "Stock count" and trial.row.family == "behavior"
        )
        self.case = Path.cwd() / "native-test"
        self.original = self.project.files[self.project.api_source]
        self.changed = self.trial.probe.replacement(self.original)
        self.runner = NativeRunner.__new__(NativeRunner)
        self.runner.project = self.project
        self.runner.evidence = []

    def _capture(self, *, nested: bool, malformed_browser: bool) -> Capture:
        oracle = self.trial.oracle
        assert oracle is not None
        selected = self.trial.selection
        spec = str(self.case / self.project.spec)
        parent = {"filename": spec, "id": spec}
        scenario = {
            "filename": spec,
            "id": f"{spec}:3",
            "parentId": spec,
            "name": selected.name,
            "line": selected.line,
        }
        frames = [
            "Traceback (most recent call last):",
            f'  File "{self.case / oracle.member}", line {oracle.line}, in {oracle.function}',
        ]
        if nested:
            frames.append(
                f'  File "{self.case / "step_impl/other.py"}", line 2, in unrelated'
            )
        frames.append("AssertionError: " + oracle.failure)
        error = {
            "text": oracle.step,
            "filename": spec,
            "message": oracle.failure,
            "stackTrace": "\n".join(frames),
        }
        events = [
            {"type": "suiteStart"},
            {"type": "specStart", **parent},
            {"type": "scenarioStart", **scenario},
            {
                "type": "scenarioEnd",
                **scenario,
                "result": {"status": "fail", "errors": [error]},
            },
            {"type": "specEnd", **parent, "result": {"status": "fail"}},
            {"type": "suiteEnd", "result": {"status": "fail"}},
        ]
        hooks = [
            {
                "scenario": selected.name,
                "step": step,
                "failed": step == oracle.step,
                "message": oracle.failure if step == oracle.step else "",
            }
            for step in selected.steps
        ]
        browser = {
            "upstream_sha256": hashlib.sha256(self.original).hexdigest(),
            "delivered_sha256": hashlib.sha256(self.changed).hexdigest(),
            "observed": 12,
            "chromium": VERSIONS["chromium"],
            "apply": True,
        }
        return Capture(
            self.case,
            1,
            "\n".join(map(json.dumps, events)).encode(),
            "\n".join(map(json.dumps, hooks)).encode(),
            b"{" if malformed_browser else json.dumps(browser).encode(),
            (("GET", "/", None), ("GET", self.project.api_path, None)),
            spec=Path(self.project.spec),
        )

    def test_exact_terminal_oracle_and_native_evidence(self) -> None:
        for nested, corrupt, report, outcome, attribution in (
            (
                False,
                False,
                ReportStatus.COMPLETE,
                RunOutcome.ASSERTION_FAIL,
                Attribution.RELEVANT_ASSERTION,
            ),
            (
                True,
                False,
                ReportStatus.COMPLETE,
                RunOutcome.ASSERTION_FAIL,
                Attribution.UNKNOWN,
            ),
            (
                False,
                True,
                ReportStatus.MALFORMED,
                RunOutcome.INFRA_ERROR,
                Attribution.UNKNOWN,
            ),
        ):
            with self.subTest(nested=nested, corrupt=corrupt):
                capture = self._capture(nested=nested, malformed_browser=corrupt)
                run = self.runner._normalize(
                    self.trial,
                    capture,
                    variant=True,
                    mutation_enabled=True,
                    original=self.original,
                    changed=self.changed,
                    before=None,
                    after=None,
                    helper=None,
                )
                self.assertEqual(
                    (run.report, run.outcome, run.attribution),
                    (report, outcome, attribution),
                )
                self.assertEqual(
                    run.activation,
                    Activation.UNKNOWN if corrupt else Activation.ACTIVATED,
                )
                proof = self.runner.evidence[-1]
                self.assertTrue(run.requests_verified)
                self.assertEqual(proof["target"], "/api/inventory#/stock")
                self.assertEqual(proof["browser"] is None, corrupt)
