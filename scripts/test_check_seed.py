"""Self-tests for the seed checker; standard library only."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from check_seed import ROOT, validate


class SeedCheckerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "seed"
        shutil.copytree(
            ROOT,
            self.root,
            ignore=shutil.ignore_patterns(
                ".git", ".venv", "__pycache__", ".mutation", ".quality"
            ),
        )

    def test_seed_valid(self):
        self.assertEqual(validate(self.root), [])

    def test_missing_file(self):
        (self.root / "AGENTS.md").unlink()
        self.assertTrue(
            any("Missing required file: AGENTS.md" in e for e in validate(self.root))
        )

    def test_missing_brand_asset(self):
        (self.root / "assets/branding/mutant-logo.png").unlink()
        self.assertTrue(
            any(
                "Missing required file: assets/branding/mutant-logo.png" in e
                for e in validate(self.root)
            )
        )

    def test_broken_link(self):
        (self.root / "broken.md").write_text(
            "[broken](does-not-exist.md)\n", encoding="utf-8"
        )
        self.assertTrue(any("Broken local link" in e for e in validate(self.root)))

    def test_adr_status_mismatch(self):
        path = self.root / "docs/adr/ADR-0001-scope-python-gauge-playwright.md"
        path.write_text(
            path.read_text(encoding="utf-8").replace(
                "Status: Accepted", "Status: Proposed"
            ),
            encoding="utf-8",
        )
        self.assertTrue(
            any("inconsistent in registry" in e for e in validate(self.root))
        )

    def test_duplicate_gate(self):
        path = self.root / "docs/quality/gates.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["gates"].append(manifest["gates"][0])
        path.write_text(json.dumps(manifest), encoding="utf-8")
        self.assertTrue(any("duplicates" in e for e in validate(self.root)))


if __name__ == "__main__":
    unittest.main()
