"""Expand the fixed NiceGUI demo's allowlisted labels without loading its app."""

import hashlib
import json
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path

from .campaign import Limits
from .identity import canonical_id
from .nicegui import OPERATOR, OPERATOR_VERSION, LabelMutation
from .project import VERSIONS, Oracle
from .report import Entry, Family
from .testware import gauge_selection
from .workspace import checked_directory, read_member

SPEC = "specs/availability.spec"
STEPS = "step_impl/nicegui_steps.py"
SCENARIOS = ("Visibility oracle", "Value oracle")
ORACLE_STEP = "The availability label shows seven items"
VERSIONS_USED = {**VERSIONS, "python": "3.12.4", "nicegui": "4.1.0"}
DISCOVERY_LIMITS = Limits(seconds=300, experiment_seconds=45, max_mutants=20)


def value_oracle(replacement: str) -> Oracle:
    failure = f"Expected Available items: 7, observed {replacement}"
    return Oracle(ORACLE_STEP, STEPS, "seven_items", failure)


def demo_sources(root: Path, config: str) -> dict[str, bytes]:
    root = checked_directory(root)
    inputs = (
        "__main__.py",
        "application.py",
        "requirements.txt",
        "manifest.json",
        SPEC,
        STEPS,
    )
    if config.casefold() in {
        member.casefold() for member in inputs
    } or not config.endswith(".toml"):
        raise ValueError("Select a separate NiceGUI discovery TOML file")
    return {member: read_member(root, member) for member in (*inputs, config)}


@dataclass(frozen=True)
class DiscoveredLabels:
    source: dict[str, bytes]
    fingerprint: str
    entries: tuple[Entry, ...]
    mutations: dict[str, LabelMutation]
    plan: bytes


def discover_labels(root: Path, config: str) -> DiscoveredLabels:
    source = demo_sources(root, config)
    settings = tomllib.loads(source[config].decode("utf-8"))
    discovery = settings.get("discovery")
    if (
        settings.keys() != {"schema_version", "backend", "discovery"}
        or type(settings["schema_version"]) is not int
        or settings["schema_version"] != 1
        or settings["backend"] != "nicegui"
        or not isinstance(discovery, dict)
        or discovery.keys() != {"labels"}
        or not isinstance(discovery["labels"], list)
        or not 1
        <= len(discovery["labels"])
        <= DISCOVERY_LIMITS.max_mutants // len(SCENARIOS)
    ):
        raise ValueError("Declare a bounded NiceGUI label discovery configuration")

    allowed: list[LabelMutation] = []
    seen: set[int] = set()
    for label in discovery["labels"]:
        if not isinstance(label, dict) or label.keys() != {
            "element_id",
            "original",
            "values",
        }:
            raise ValueError(
                "Declare a NiceGUI label element, original text and allowed values"
            )
        values = label["values"]
        if (
            not isinstance(values, list)
            or not 1
            <= len(values)
            <= DISCOVERY_LIMITS.max_mutants // len(SCENARIOS) - len(allowed)
            or any(not isinstance(value, str) for value in values)
            or len(set(values)) != len(values)
        ):
            raise ValueError("NiceGUI discovery values must be bounded, distinct texts")
        mutations = [
            LabelMutation(label["element_id"], label["original"], value)
            for value in values
        ]
        element_id = mutations[0].element_id
        if element_id in seen:
            raise ValueError("Duplicate NiceGUI discovery element")
        for mutation in mutations:
            value_oracle(mutation.replacement)
        seen.add(element_id)
        allowed.extend(mutations)

    fingerprint = canonical_id(
        [
            1,
            OPERATOR,
            OPERATOR_VERSION,
            VERSIONS_USED,
            asdict(DISCOVERY_LIMITS),
            {name: hashlib.sha256(body).hexdigest() for name, body in source.items()},
        ]
    )
    entries = []
    choices: dict[str, LabelMutation] = {}
    try:
        value_oracle(allowed[0].replacement).locate(source[STEPS])
    except (SyntaxError, RecursionError, UnicodeError) as error:
        raise ValueError("The NiceGUI oracle source cannot be parsed") from error
    for scenario in SCENARIOS:
        _, steps = gauge_selection(source[SPEC], scenario)
        if len(steps) != len(set(steps)) or (
            scenario == SCENARIOS[1] and ORACLE_STEP not in steps
        ):
            raise ValueError(
                "The NiceGUI demo scenarios must have identifiable steps and the declared value oracle"
            )
        for mutation in allowed:
            identity = canonical_id([fingerprint, scenario, asdict(mutation)])
            choices[identity] = mutation
            entries.append(Entry(identity, Family.BEHAVIOR, OPERATOR, scenario, None))
    rows = tuple(sorted(entries, key=lambda row: row.id))
    data = {
        "schema_version": 1,
        "fingerprint": fingerprint,
        "discovery": {"backend": "nicegui"},
        "experiments": [
            {
                "id": row.id,
                "scenario": row.scenario,
                "operator": OPERATOR,
                "field": "text",
                **asdict(choices[row.id]),
            }
            for row in rows
        ],
    }
    plan = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()
    return DiscoveredLabels(source, fingerprint, rows, choices, plan)
