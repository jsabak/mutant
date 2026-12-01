"""Validate the development seed only; this does not test the future library."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = (
    "AGENTS.md",
    "START_HERE.md",
    "BOOTSTRAP_PROMPT.md",
    "PROJECT_STATE.md",
    "README.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "docs/PRODUCT.md",
    "docs/ARCHITECTURE.md",
    "docs/EXPERIMENTS.md",
    "docs/OPERATORS.md",
    "docs/ROADMAP.md",
    "docs/RELEASE.md",
    "docs/THREAT_MODEL.md",
    "docs/quality/COST_OF_QUALITY.md",
    "docs/quality/GATES.md",
    "docs/quality/AI_REVIEW.md",
    "docs/quality/ACCEPTANCE.md",
    "docs/quality/EVIDENCE_TEMPLATE.md",
    "docs/quality/CI_BLUEPRINT.md",
    "docs/quality/gates.json",
    "docs/research/REUSE_SPIKE.md",
    "docs/adr/README.md",
    "docs/adr/TEMPLATE.md",
    "docs/adr/ADR-0012-product-identity.md",
    "assets/branding/README.md",
    "assets/branding/mutant-logo.png",
    "assets/branding/mutant-logo-white.png",
    "prompts/REVIEW.md",
    "prompts/HANDOFF.md",
    "evidence/INDEX.md",
    "examples/PROPOSED_CONFIG.toml",
)
VALID_STATUS = {"Accepted", "Proposed", "Superseded", "Rejected"}
LINK = re.compile(r"(?<!!)\[[^\]\n]+\]\(([^()\s]+)\)")


def markdown_files(root: Path):
    ignored = {
        ".git",
        ".venv",
        "venv",
        ".mutation",
        ".quality",
        "build",
        "dist",
        "node_modules",
    }
    for path in sorted(root.rglob("*.md")):
        if not ignored.intersection(path.relative_to(root).parts):
            yield path


def validate(root: Path) -> list[str]:
    errors: list[str] = []
    for name in REQUIRED:
        if not (root / name).is_file():
            errors.append(f"Missing required file: {name}")
    for path in markdown_files(root):
        relative = path.relative_to(root)
        content = path.read_text(encoding="utf-8")
        # Skip fenced code blocks: examples are not navigation links.
        content = re.sub(r"^```[^\n]*\n.*?^```[ \t]*$", "", content, flags=re.M | re.S)
        for raw in LINK.findall(content):
            if raw.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target = unquote(raw.split("#", 1)[0])
            if not (path.parent / target).exists():
                errors.append(f"Broken local link in {relative}: {raw}")
    adr_dir = root / "docs/adr"
    registry_path = adr_dir / "README.md"
    if registry_path.is_file():
        registry = registry_path.read_text(encoding="utf-8")
        ids: set[str] = set()
        for path in sorted(adr_dir.glob("ADR-*.md")):
            match = re.fullmatch(r"ADR-(\d{4})-[a-z0-9-]+\.md", path.name)
            if not match:
                errors.append(f"Invalid ADR filename: {path.name}")
                continue
            identifier = f"ADR-{match.group(1)}"
            if identifier in ids:
                errors.append(f"Duplicate ADR ID: {identifier}")
            ids.add(identifier)
            content = path.read_text(encoding="utf-8")
            status = re.search(r"^- Status: (.+)$", content, re.M)
            if not status or status.group(1) not in VALID_STATUS:
                errors.append(f"Invalid ADR status: {path.name}")
                continue
            if not content.startswith(f"# {identifier}:"):
                errors.append(f"ADR title mismatch: {path.name}")
            expected = f"| [{identifier}]({path.name}) | {status.group(1)} |"
            if expected not in registry:
                errors.append(f"ADR missing or inconsistent in registry: {identifier}")
        initial = {f"ADR-{n:04d}" for n in range(1, 13)}
        if not initial <= ids:
            errors.append(f"Missing initial ADRs: {sorted(initial - ids)}")
    manifest_path = root / "docs/quality/gates.json"
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            gate_ids = [g["id"] for g in manifest["gates"]]
            expected_gates = {f"QG-{n:02d}" for n in range(11)}
            if len(set(gate_ids)) != len(gate_ids) or not expected_gates <= set(
                gate_ids
            ):
                errors.append("Gate manifest missing required IDs or has duplicates")
            gate_doc = (root / "docs/quality/GATES.md").read_text(encoding="utf-8")
            for gate in manifest["gates"]:
                if gate["id"] not in gate_doc:
                    errors.append(f"Undocumented gate: {gate['id']}")
                if gate["required_from"] not in {f"M{n}" for n in range(5)}:
                    errors.append(f"Invalid milestone: {gate['id']}")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors.append(f"Invalid gate manifest or documentation: {exc}")
    return errors


def main() -> int:
    errors = validate(ROOT)
    if errors:
        print("Seed validation FAILED:")
        for error in errors:
            print(f"- {error}")
        return 1
    print(
        "Seed validation PASS: required files, local links, ADR registry, gate manifest."
    )
    print("No product implementation or product quality gates have been executed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
