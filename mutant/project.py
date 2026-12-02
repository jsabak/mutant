"""Load the immutable inputs and plan a trusted synthetic Gauge campaign."""

import ast
import hashlib
import json
import re
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from .browser_boundary import MAX_BODY
from .campaign import Limits, Thresholds
from .checkout_evidence import Selection
from .extensions import OperatorRegistry
from .gauge_runner import GETGAUGE_VERSION
from .identity import canonical_id
from .probe import HTTP_REPLACE, Probe, fixture_path, strict_object
from .report import MAX_PLANNED, Entry, Family
from .testware import Operator, Plan, Target, UnsupportedTestware, gauge_selection, plan
from .workspace import checked_directory, read_member, relative_member

SPEC_PATTERN = r"specs/[a-zA-Z0-9_-]+\.spec"
STEP_PATTERN = r"step_impl/[a-zA-Z0-9_-]+\.py"
VERSIONS = {
    "python": "3.12.4",
    "gauge": "1.6.35",
    "getgauge": GETGAUGE_VERSION,
    "playwright": "1.65.2",
    "chromium": "159.0.8154.6",
}


@dataclass(frozen=True)
class Oracle:
    step: str
    member: str
    function: str
    failure: str
    line: int | None = None

    def __post_init__(self) -> None:
        if (
            not isinstance(self.step, str)
            or not 1 <= len(self.step) <= 160
            or not self.step.isprintable()
            or not isinstance(self.member, str)
            or re.fullmatch(STEP_PATTERN, self.member) is None
            or not isinstance(self.function, str)
            or not self.function.isidentifier()
            or not isinstance(self.failure, str)
            or not 1 <= len(self.failure) <= 512
            or not self.failure.isprintable()
        ):
            raise ValueError("Invalid declared Gauge oracle")

    def locate(self, source: bytes) -> "Oracle":
        module = ast.parse(source)
        functions = [
            node
            for node in module.body
            if isinstance(node, ast.FunctionDef) and node.name == self.function
        ]
        assertions = [
            node
            for function in functions
            for node in ast.walk(function)
            if isinstance(node, ast.Assert)
        ]
        if len(functions) != 1 or len(assertions) != 1:
            raise ValueError(
                "The declared Gauge oracle needs one unique source assertion"
            )
        return replace(self, line=assertions[0].lineno)


@dataclass(frozen=True)
class Trial:
    row: Entry
    selection: Selection
    mutant_selection: Selection
    probe: Probe
    oracle: Oracle | None
    edit: Plan | None
    unsupported: str | None

    def intervention(self) -> tuple[object, ...]:
        if self.unsupported is not None:
            return (self.row.id,)
        if self.edit is not None:
            return (self.selection, self.edit.target.member, self.edit.after)
        return (
            self.selection,
            self.probe.field,
            self.probe.original,
            self.probe.changed,
        )


@dataclass(frozen=True)
class Project:
    root: Path
    config: str
    spec: str
    step_sources: tuple[str, ...]
    html: str
    api_source: str
    api_path: str
    files: dict[str, bytes]
    limits: Limits
    thresholds: dict[Family, Thresholds]
    fingerprint: str
    trials: tuple[Trial, ...]

    def plan_data(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "fingerprint": self.fingerprint,
            "experiments": [
                {
                    "id": trial.row.id,
                    "family": trial.row.family,
                    "operator": trial.row.operator,
                    "scenario": trial.row.scenario,
                    "edit": trial.edit.id if trial.edit else None,
                    "unsupported": trial.unsupported,
                }
                for trial in self.trials
            ],
        }

    def plan_bytes(self) -> bytes:
        return (
            json.dumps(self.plan_data(), ensure_ascii=False, indent=2) + "\n"
        ).encode()

    def originals_intact(self) -> bool:
        return all(
            read_member(self.root, name) == body for name, body in self.files.items()
        )


def _trial(
    declaration: dict[str, Any],
    files: dict[str, bytes],
    spec: str,
    api: str,
    fingerprint: str,
    extensions: OperatorRegistry,
) -> Trial:
    scenario = declaration["scenario"]
    operator = declaration["operator"]
    probe = Probe(**declaration["probe"])
    probe.replacement(files[api])
    line, steps = gauge_selection(files[spec], scenario)
    if len(steps) != len(set(steps)):
        raise ValueError("A campaign scenario must have identifiable, unique steps")
    selection = Selection(scenario, line, steps)
    mutant_selection = selection
    oracle = None
    if "oracle" in declaration:
        specification = declaration["oracle"]
        if specification.keys() != {"step", "member", "function", "failure"}:
            raise ValueError("Invalid declared Gauge oracle fields")
        oracle = Oracle(**specification)
        if oracle.step not in steps or oracle.member not in files:
            raise ValueError("The declared oracle is absent from the source snapshot")
        oracle = oracle.locate(files[oracle.member])
    edit = None
    unsupported = None
    common = {"scenario", "operator", "probe", "oracle"}
    if operator == HTTP_REPLACE:
        if oracle is None or declaration.keys() - common:
            raise ValueError(
                "A behavior intervention needs one explicit assertion relationship"
            )
        family = Family.BEHAVIOR
    else:
        member = declaration["member"]
        registered = operator in extensions.versions()
        builtin = Operator.GAUGE_ARGUMENT if registered else Operator(operator)
        gauge = builtin in {Operator.GAUGE_REMOVE, Operator.GAUGE_ARGUMENT}
        family = Family.SPEC if gauge else Family.TEST_CODE
        if declaration.keys() - (
            common | {"member", "scope", "site", "replacement"}
        ) or (
            (gauge and (member != spec or declaration["scope"] != scenario))
            or (not gauge and re.fullmatch(STEP_PATTERN, member) is None)
            or member not in files
        ):
            raise ValueError("The testware target is outside the selected source")
        try:
            if registered:
                if "replacement" in declaration:
                    raise ValueError("The extension supplies its own alternative")
                target = extensions.gauge_target(
                    operator, member, scenario, declaration["site"]
                )
            else:
                target = Target(
                    builtin,
                    member,
                    declaration["scope"],
                    declaration["site"],
                    declaration.get("replacement"),
                )
            edit = plan(target, files[member])
        except UnsupportedTestware as error:
            unsupported = str(error)
        if edit is not None and gauge:
            variant = (
                files[member][: edit.start]
                + edit.replacement
                + files[member][edit.end :]
            )
            changed_line, changed_steps = gauge_selection(variant, scenario)
            if len(changed_steps) != len(set(changed_steps)):
                raise ValueError("The variant has ambiguous step evidence")
            mutant_selection = Selection(scenario, changed_line, changed_steps)
    identity = canonical_id([1, fingerprint, declaration, edit.id if edit else None])
    return Trial(
        Entry(identity, family, operator, scenario, None),
        selection,
        mutant_selection,
        probe,
        oracle,
        edit,
        unsupported,
    )


def load_project(
    root: Path, config: str, *, extensions: OperatorRegistry | None = None
) -> Project:
    if extensions is None:
        extensions = OperatorRegistry()
    root = checked_directory(root)
    source = read_member(root, config)
    try:
        data = tomllib.loads(source.decode("utf-8"))
        if data.keys() - {
            "schema_version",
            "spec",
            "steps",
            "application",
            "experiments",
            "limits",
            "thresholds",
        }:
            raise ValueError("Unknown campaign settings")
        if type(data["schema_version"]) is not int or data["schema_version"] != 1:
            raise ValueError("Unsupported campaign schema")
        spec = data["spec"]
        steps = data["steps"]
        if (
            re.fullmatch(SPEC_PATTERN, spec) is None
            or not isinstance(steps, list)
            or not 1 <= len(steps) <= 20
            or "step_impl/__init__.py" not in steps
            or any(re.fullmatch(STEP_PATTERN, member) is None for member in steps)
        ):
            raise ValueError(
                "Only one spec and explicitly listed Python step files are supported"
            )
        application = data["application"]
        if application.keys() != {"html", "response", "path"}:
            raise ValueError(
                "The fixture needs HTML bytes, response bytes and one path"
            )
        html, api_source = application["html"], application["response"]
        api_path = fixture_path(application["path"])
        if (
            relative_member(html).suffix != ".html"
            or relative_member(api_source).suffix != ".json"
        ):
            raise ValueError("The fixture requires .html and .json resources")
        files = {config: source}
        members = ("manifest.json", spec, *steps, html, api_source)
        if (
            len({member.casefold() for member in (*members, config)})
            != len(members) + 1
        ):
            raise ValueError(
                "Source member names must be distinct across supported platforms"
            )
        for member in members:
            files[member] = read_member(root, member)
        if strict_object(files["manifest.json"]) != {
            "Language": "python",
            "Plugins": [],
        }:
            raise ValueError(
                "Use an explicit Python Gauge manifest with no extra plugins"
            )
        if not 0 < len(files[html]) <= MAX_BODY:
            raise ValueError("The HTML fixture exceeds the allowed size")
        limits = Limits(**data.get("limits", {}))
        thresholds = {
            Family(family): Thresholds(**limits)
            for family, limits in data.get("thresholds", {}).items()
        }
        experiments = data["experiments"]
        if (
            not isinstance(experiments, list)
            or not 1 <= len(experiments) <= MAX_PLANNED
        ):
            raise ValueError(
                "The campaign needs a bounded list of declared experiments"
            )
        fingerprint = canonical_id(
            {
                "files": {
                    name: hashlib.sha256(body).hexdigest()
                    for name, body in files.items()
                },
                "versions": VERSIONS,
                "extensions": extensions.versions(),
                "schema": 1,
            }
        )
        trials = tuple(
            sorted(
                (
                    _trial(item, files, spec, api_source, fingerprint, extensions)
                    for item in experiments
                ),
                key=lambda item: item.row.id,
            )
        )
        if len({trial.row.id for trial in trials}) != len(trials):
            raise ValueError("Duplicate campaign experiment")
        if len({trial.intervention() for trial in trials}) != len(trials):
            raise ValueError("Duplicate executed intervention")
    except (
        AttributeError,
        KeyError,
        TypeError,
        RecursionError,
        SyntaxError,
        UnicodeError,
    ) as error:
        raise ValueError("Malformed campaign configuration") from error
    return Project(
        root,
        config,
        spec,
        tuple(steps),
        html,
        api_source,
        api_path,
        files,
        limits,
        thresholds,
        fingerprint,
        trials,
    )
