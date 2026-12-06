"""Reconcile per-family verdicts and render the versioned report."""

import json
import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from enum import StrEnum
from html import escape
from itertools import groupby
from typing import Any

from .classifier import (
    Activation,
    Attribution,
    Baseline,
    Disposition,
    Evidence,
    PlanValidity,
    ReportStatus,
    RunOutcome,
    classify,
)
from .identity import canonical_id

SCHEMA_VERSION = 1
REPORT_LIMIT = 2 * 1024 * 1024
MAX_PLANNED = 1_000


class Family(StrEnum):
    BEHAVIOR = "behavior"
    SPEC = "spec"
    TEST_CODE = "test_code"


class Stop(StrEnum):
    TIME = "TIME_BUDGET"
    LIMIT = "MUTANT_LIMIT"
    CANCEL = "CANCELLED"
    RUNNER = "RUNNER_ERROR"


def _digest(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def comparison_ids(exact_id: str) -> tuple[str, str]:
    return canonical_id([exact_id, "pair"]), canonical_id([exact_id, "weakened"])


@dataclass(frozen=True)
class ComparisonArm:
    id: str
    weakened: bool

    def __post_init__(self) -> None:
        if not _digest(self.id) or type(self.weakened) is not bool:
            raise ValueError("Invalid text assertion comparison arm")


@dataclass(frozen=True)
class Entry:
    id: str
    family: Family
    operator: str
    scenario: str
    evidence: Evidence | None
    comparison: ComparisonArm | None = None

    def __post_init__(self) -> None:
        if (
            not _digest(self.id)
            or not isinstance(self.family, Family)
            or not isinstance(self.operator, str)
            or re.fullmatch(r"[a-z][a-z0-9_.-]{0,79}", self.operator) is None
            or not isinstance(self.scenario, str)
            or not self.scenario.strip()
            or len(self.scenario) > 160
            or not self.scenario.isprintable()
            or self.evidence is not None
            and not isinstance(self.evidence, Evidence)
            or (self.comparison is not None)
            != (self.operator == "python.pw.assert.weaken")
            or self.comparison is not None
            and (
                not isinstance(self.comparison, ComparisonArm)
                or self.family is not Family.BEHAVIOR
            )
        ):
            raise ValueError("Invalid experiment entry")


@dataclass(frozen=True)
class Report:
    fingerprint: str
    entries: tuple[Entry, ...]
    stop: Stop | None = None

    def __post_init__(self) -> None:
        if (
            not _digest(self.fingerprint)
            or not isinstance(self.entries, tuple)
            or len(self.entries) > MAX_PLANNED
            or any(not isinstance(entry, Entry) for entry in self.entries)
            or len({entry.id for entry in self.entries}) != len(self.entries)
            or self.stop is not None
            and not isinstance(self.stop, Stop)
            or any(entry.evidence is None for entry in self.entries)
            != (self.stop is not None)
        ):
            raise ValueError("Invalid or contradictory campaign result")
        for pair_id, pair in _comparison_groups(self.entries).items():
            if (
                len(pair) != 2
                or {arm.weakened for _, arm in pair} != {False, True}
                or pair[0][0].scenario != pair[1][0].scenario
            ):
                raise ValueError("A text assertion comparison needs two matched arms")
            exact, weakened = sorted(pair, key=lambda item: item[1].weakened)
            if (pair_id, weakened[0].id) != comparison_ids(exact[0].id):
                raise ValueError("Text assertion comparison identities disagree")

    def data(self) -> dict[str, Any]:
        rows: list[dict[str, Any]] = []
        for entry in self.entries:
            evidence = entry.evidence
            rows.append(
                {
                    "id": entry.id,
                    "family": entry.family,
                    "operator": entry.operator,
                    "scenario": entry.scenario,
                    "evidence": asdict(evidence) if evidence is not None else None,
                    "verdict": asdict(classify(evidence))
                    if evidence is not None
                    else None,
                    **(
                        {"comparison": asdict(entry.comparison)}
                        if entry.comparison
                        else {}
                    ),
                }
            )
        result = {
            "schema_version": SCHEMA_VERSION,
            "fingerprint": self.fingerprint,
            "status": "COMPLETE" if self.stop is None else "INCOMPLETE",
            "stop": self.stop,
            "families": {
                family: _metrics(group)
                for family, group in groupby(
                    sorted(
                        (row for row in rows if "comparison" not in row),
                        key=lambda row: row["family"],
                    ),
                    key=lambda row: row["family"],
                )
            },
            "entries": rows,
        }
        pairs = _comparison_groups(self.entries)
        if pairs:
            result["comparisons"] = [
                _comparison_result(pair_id, pair)
                for pair_id, pair in sorted(pairs.items())
            ]
        return result

    def json(self) -> str:
        return json.dumps(self.data(), ensure_ascii=False, indent=2) + "\n"


def _comparison_groups(
    entries: Iterable[Entry],
) -> dict[str, list[tuple[Entry, ComparisonArm]]]:
    pairs: dict[str, list[tuple[Entry, ComparisonArm]]] = {}
    for entry in entries:
        if entry.comparison is not None:
            pairs.setdefault(entry.comparison.id, []).append((entry, entry.comparison))
    return pairs


def _comparison_result(
    pair_id: str, pair: list[tuple[Entry, ComparisonArm]]
) -> dict[str, Any]:
    exact, weakened = (
        entry for entry, _ in sorted(pair, key=lambda item: item[1].weakened)
    )
    dispositions = tuple(
        classify(entry.evidence).disposition if entry.evidence is not None else None
        for entry in (exact, weakened)
    )
    match dispositions:
        case (None, _) | (_, None):
            outcome = "PENDING"
        case (Disposition.DETECTED, Disposition.SURVIVED):
            outcome = "DETECTION_LOST"
        case (Disposition.DETECTED, Disposition.DETECTED):
            outcome = "BOTH_DETECTED"
        case (Disposition.SURVIVED, Disposition.SURVIVED):
            outcome = "BOTH_SURVIVED"
        case _:
            outcome = "INCONCLUSIVE"
    return {
        "id": pair_id,
        "scenario": exact.scenario,
        "exact": exact.id,
        "weakened": weakened.id,
        "outcome": outcome,
    }


def _metrics(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    counts = dict.fromkeys(Disposition, 0)
    planned = eligible = activated = pending = 0
    for row in rows:
        planned += 1
        evidence = row["evidence"]
        if evidence is None:
            pending += 1
            continue
        counts[row["verdict"]["disposition"]] += 1
        if (
            evidence["plan"] is PlanValidity.VALID
            and evidence["baseline"] is Baseline.PASS
        ):
            eligible += 1
            activated += int(evidence["activation"] is Activation.ACTIVATED)
    detected = counts[Disposition.DETECTED]
    conclusive = detected + counts[Disposition.SURVIVED]
    return {
        "planned": planned,
        "eligible": eligible,
        "activated": activated,
        "pending": pending,
        "conclusive": conclusive,
        "excluded": planned - pending - conclusive,
        "detection_rate": detected / conclusive if conclusive else None,
        "activation_coverage": activated / planned,
        "conclusive_coverage": conclusive / planned,
        "dispositions": counts,
    }


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("Duplicate JSON member")
    return value


def _read_evidence(data: dict[str, Any]) -> Evidence:
    return Evidence(
        plan=PlanValidity(data["plan"]),
        baseline=Baseline(data["baseline"]),
        report=ReportStatus(data["report"]),
        activation=Activation(data["activation"]),
        outcome=RunOutcome(data["outcome"]),
        attribution=Attribution(data["attribution"]),
        causal_execution_break=data["causal_execution_break"],
    )


def load_report(raw: bytes) -> Report:
    """Reconstruct evidence and reject forged counts or decisions."""
    if len(raw) > REPORT_LIMIT:
        raise ValueError("Report exceeds the read limit")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        rows = data["entries"]
        if not isinstance(rows, list) or len(rows) > MAX_PLANNED:
            raise ValueError("Invalid report entries")
        report = Report(
            data["fingerprint"],
            tuple(
                Entry(
                    row["id"],
                    Family(row["family"]),
                    row["operator"],
                    row["scenario"],
                    _read_evidence(row["evidence"])
                    if row["evidence"] is not None
                    else None,
                    ComparisonArm(**row["comparison"]) if "comparison" in row else None,
                )
                for row in rows
            ),
            Stop(data["stop"]) if data["stop"] is not None else None,
        )
        if json.dumps(data, sort_keys=True, allow_nan=False) != json.dumps(
            report.data(), sort_keys=True
        ):
            raise ValueError("Report contradicts its evidence or schema")
    except (KeyError, TypeError, RecursionError, UnicodeError) as error:
        raise ValueError("Invalid campaign report") from error
    return report


def render_html(report: Report) -> str:
    data = report.data()
    state = data["status"]
    if report.stop is not None:
        state += f" ({report.stop.value})"
    lines = [
        "<!doctype html>",
        '<html lang="en"><meta charset="utf-8"><title>MUTANT report</title>',
        "<h1>MUTANT report</h1>",
        f"<p>{state}</p><p>Plan fingerprint <code>{report.fingerprint}</code></p>",
        "<h2>Results by experiment family</h2>",
    ]
    for family, counts in data["families"].items():
        rate = counts["detection_rate"]
        displayed_rate = "N/A" if rate is None else f"{rate:.1%}"
        lines.append(
            f"<h3>{family}</h3>"
            f"<p>Conditional detection rate {displayed_rate} "
            f"({counts['dispositions']['DETECTED']}/{counts['conclusive']}).</p>"
            f"<p>Activation coverage {counts['activation_coverage']:.1%}. "
            f"Conclusive coverage {counts['conclusive_coverage']:.1%}.</p>"
            "<dl>"
            + "".join(
                f"<dt>{key}</dt><dd>{counts[key]}</dd>"
                for key in (
                    "planned",
                    "eligible",
                    "activated",
                    "conclusive",
                    "excluded",
                    "pending",
                )
            )
            + "</dl>"
        )
    if "comparisons" in data:
        lines.append("<h2>Paired Playwright text assertions</h2><ul>")
        for pair in data["comparisons"]:
            lines.append(
                f"<li>{escape(pair['scenario'])} — {pair['outcome']} "
                f"(exact <code>{pair['exact']}</code>, weakened <code>{pair['weakened']}</code>)</li>"
            )
        lines.append("</ul>")
    lines.extend(
        (
            "<h2>Experiments</h2><table>",
            "<thead><tr><th>Family</th><th>Operator</th><th>Scenario</th><th>ID</th>"
            "<th>Verdict</th><th>Reason</th></tr></thead><tbody>",
        )
    )
    for row in data["entries"]:
        verdict = row["verdict"] or {
            "disposition": "PENDING",
            "reason": "Campaign stopped",
        }
        cells = (
            row["family"],
            row["operator"],
            row["scenario"],
            row["id"],
            verdict["disposition"],
            verdict["reason"],
        )
        lines.append(
            "<tr>" + "".join(f"<td>{escape(cell)}</td>" for cell in cells) + "</tr>"
        )
    return "\n".join([*lines, "</tbody></table></html>", ""])
