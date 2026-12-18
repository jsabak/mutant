"""Load the immutable inputs and plan a trusted synthetic Gauge campaign."""

import ast
import hashlib
import json
import platform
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
from .probe import HTTP_OPERATORS, HTTP_REPLACE, Probe, fixture_path, strict_object
from .report import MAX_PLANNED, ComparisonArm, Entry, Family, comparison_ids
from .testware import (
    GAUGE_OPERATORS,
    Operator,
    Plan,
    Target,
    UnsupportedTestware,
    gauge_selection,
    gauge_steps,
    plan,
    playwright_assertions,
)
from .workspace import checked_directory, read_member, relative_member, spec_members

SPEC_PATTERN = r"specs/[a-zA-Z0-9_-]+\.spec"
STEP_PATTERN = r"step_impl/[a-zA-Z0-9_-]+\.py"
VERSIONS = {
    "python": platform.python_version(),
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
    spec: str

    def applied_edit(self, variant: bool) -> Plan | None:
        arm = self.row.comparison
        edited = arm.weakened if arm is not None else variant
        return self.edit if edited else None

    def intervention(self) -> tuple[object, ...]:
        if self.unsupported is not None:
            return (self.row.id,)
        if self.edit is not None:
            if self.row.comparison is not None:
                return (self.row.comparison.id, self.row.comparison.weakened)
            return (self.spec, self.selection, self.edit.target.member, self.edit.after)
        return (
            self.spec,
            self.selection,
            self.probe.field,
            canonical_id([self.probe.original, self.probe.changed]),
        )


@dataclass(frozen=True)
class Project:
    root: Path
    config: str
    specs: tuple[str, ...]
    step_sources: tuple[str, ...]
    html: str
    api_source: str
    api_path: str
    files: dict[str, bytes]
    limits: Limits
    thresholds: dict[Family, Thresholds]
    fingerprint: str
    trials: tuple[Trial, ...]
    discovery_skips: tuple[dict[str, str], ...] | None = None
    spec_dir: str | None = None

    @property
    def spec(self) -> str:
        if len(self.specs) != 1:
            raise ValueError("A folder campaign has a separate spec for each trial")
        return self.specs[0]

    def plan_data(self) -> dict[str, Any]:
        experiments = []
        for trial in self.trials:
            edit = trial.edit
            row: dict[str, Any] = {
                "id": trial.row.id,
                "family": trial.row.family,
                "operator": trial.row.operator,
                "scenario": trial.row.scenario,
                "edit": edit.id if edit else None,
                "unsupported": trial.unsupported,
            }
            if self.spec_dir is not None:
                row["spec"] = trial.spec
            if trial.row.comparison is not None:
                arm = trial.row.comparison
                row["comparison"] = {"id": arm.id, "weakened": arm.weakened}
            if self.discovery_skips is not None and edit is not None:
                row.update(
                    member=edit.target.member, line=edit.line, scope=edit.target.scope
                )
            if self.discovery_skips is not None and (
                trial.row.operator in HTTP_OPERATORS or trial.row.comparison is not None
            ):
                row.update(
                    field=trial.probe.field,
                    original=trial.probe.original,
                    replacement=trial.probe.changed,
                )
                if trial.probe.display is not None:
                    row["display"] = trial.probe.display
                if trial.probe.remove is not None:
                    row["remove"] = trial.probe.remove
            experiments.append(row)
        result = {
            "schema_version": 1,
            "fingerprint": self.fingerprint,
            "experiments": experiments,
        }
        if self.discovery_skips is not None:
            details: dict[str, Any] = {"skipped": list(self.discovery_skips)}
            if self.spec_dir is not None:
                details["specs"] = list(self.specs)
            result["discovery"] = details
        return result

    def plan_bytes(self) -> bytes:
        return (
            json.dumps(self.plan_data(), ensure_ascii=False, indent=2) + "\n"
        ).encode()

    def originals_intact(self) -> bool:
        return (
            self.spec_dir is None
            or spec_members(self.root, self.spec_dir) == self.specs
        ) and all(
            read_member(self.root, name) == body for name, body in self.files.items()
        )


def _trial(
    declaration: dict[str, Any],
    files: dict[str, bytes],
    spec: str,
    api: str,
    fingerprint: str,
    extensions: OperatorRegistry,
    *,
    discover: bool,
) -> Trial:
    scenario = declaration["scenario"]
    operator = declaration["operator"]
    probe_settings = declaration["probe"]
    if "remove" in probe_settings and "changed" not in probe_settings:
        original = probe_settings["original"]
        removal = probe_settings["remove"]
        if removal is True:
            changed = None
        elif (
            type(removal) is int
            and isinstance(original, list)
            and 0 <= removal < len(original)
        ):
            changed = original[:removal] + original[removal + 1 :]
        else:
            raise ValueError("Invalid declared HTTP removal")
        probe_settings = {**probe_settings, "changed": changed}
    probe = Probe(**probe_settings)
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
    paired = operator == Operator.PLAYWRIGHT_WEAKEN
    if operator in HTTP_OPERATORS:
        if oracle is None or declaration.keys() - common or operator != probe.operator:
            raise ValueError(
                "A behavior intervention needs one explicit assertion relationship"
            )
        family = Family.BEHAVIOR
    else:
        member = declaration["member"]
        registered = operator in extensions.versions()
        builtin = Operator.GAUGE_ARGUMENT if registered else Operator(operator)
        gauge = builtin in GAUGE_OPERATORS
        family = (
            Family.BEHAVIOR if paired else Family.SPEC if gauge else Family.TEST_CODE
        )
        argument_fields = (
            {"argument", "original"}
            if builtin is Operator.GAUGE_ARGUMENT and not registered
            else {"original"}
            if builtin is Operator.PLAYWRIGHT_INPUT
            else set()
        )
        if declaration.keys() - (
            common | {"member", "scope", "site", "replacement"} | argument_fields
        ) or (
            builtin is Operator.GAUGE_ARGUMENT
            and (("argument" in declaration) != ("original" in declaration))
            or (
                "argument" in declaration
                and (
                    type(declaration["argument"]) is not int
                    or not isinstance(declaration["original"], str)
                )
            )
            or (gauge and (member != spec or declaration["scope"] != scenario))
            or (not gauge and re.fullmatch(STEP_PATTERN, member) is None)
            or member not in files
        ):
            raise ValueError("The testware target is outside the selected source")
        if paired and (
            not discover
            or oracle is not None
            or probe.operator != HTTP_REPLACE
            or not isinstance(probe.original, str)
            or not isinstance(probe.changed, str)
            or declaration["site"] != probe.locator
        ):
            raise ValueError(
                "Pair one exact-text matcher with a string response fault on its locator"
            )
        if builtin is Operator.GAUGE_SWAP and (
            oracle is None
            or declaration["site"] not in steps
            or steps.index(oracle.step) <= steps.index(declaration["site"]) + 1
        ):
            raise ValueError(
                "Gauge step swap needs an oracle after the selected actions"
            )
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
                    declaration.get("argument"),
                    str(probe.observation(False))
                    if paired
                    else declaration.get("original"),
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
        Entry(
            identity,
            family,
            operator,
            scenario,
            None,
            ComparisonArm(comparison_ids(identity)[0], False) if paired else None,
        ),
        selection,
        mutant_selection,
        probe,
        oracle,
        edit,
        unsupported,
        spec,
    )


def _http_declarations(settings: Any, *, folder: bool) -> list[dict[str, Any]]:
    if not isinstance(settings, list) or len(settings) > MAX_PLANNED:
        raise ValueError("Declare a bounded list of HTTP discovery targets")
    experiments: list[dict[str, Any]] = []
    for target in settings:
        required = {
            "scenario",
            "field",
            "locator",
            "original",
            "oracle",
        } | ({"spec"} if folder else set())
        if (
            not isinstance(target, dict)
            or not required <= target.keys()
            or target.keys() - (required | {"values", "swap", "remove", "display"})
            or len(target.keys() & {"values", "swap", "remove"}) != 1
        ):
            raise ValueError(
                "Declare one HTTP field, scenario, allowed values and oracle"
            )
        original = target["original"]
        values: list[Any]
        if "remove" in target:
            removal = target["remove"]
            if removal is True:
                values = [None]
            elif (
                type(removal) is int
                and isinstance(original, list)
                and 0 <= removal < len(original)
            ):
                values = [original[:removal] + original[removal + 1 :]]
            else:
                raise ValueError(
                    "Use remove = true or one valid zero-based array index"
                )
        elif "swap" in target:
            swap = target["swap"]
            if (
                not isinstance(original, list)
                or not isinstance(swap, list)
                or len(swap) != 2
                or any(
                    type(index) is not int or not 0 <= index < len(original)
                    for index in swap
                )
            ):
                raise ValueError(
                    "An HTTP array swap requires two valid zero-based indices"
                )
            left, right = swap
            changed = original.copy()
            changed[left], changed[right] = changed[right], changed[left]
            values = [changed]
        else:
            values = target["values"]
            if (
                not isinstance(values, list)
                or type(original) not in {int, str, bool}
                or any(type(value) is not type(original) for value in values)
                or len(set(values)) != len(values)
            ):
                raise ValueError(
                    "HTTP discovery values must be distinct integers, strings, or booleans matching the original type"
                )
        if not 1 <= len(values) <= MAX_PLANNED - len(experiments):
            raise ValueError(
                "HTTP discovery values must be a nonempty bounded list of distinct integers, strings, or booleans"
            )
        display = target.get("display")
        if display is not None and (
            not isinstance(display, list) or len(display) != len(values) + 1
        ):
            raise ValueError(
                "List baseline rendered text and one observation per HTTP alternative"
            )
        oracle = target["oracle"]
        if (
            not isinstance(oracle, dict)
            or oracle.keys() != {"step", "member", "function", "failure"}
            or not isinstance(oracle["failure"], str)
        ):
            raise ValueError("HTTP discovery needs an exact oracle failure message")
        declared_oracle = Oracle(**oracle)
        probe = {key: target[key] for key in ("field", "locator", "original")}
        for index, value in enumerate(values, 1):
            selected_probe = {**probe, "changed": value}
            if "remove" in target:
                selected_probe["remove"] = target["remove"]
            if display is not None:
                selected_probe["display"] = [display[0], display[index]]
            observation = Probe(**selected_probe)
            selected = replace(
                declared_oracle,
                failure=declared_oracle.failure.replace(
                    "{changed}", str(observation.observation(True))
                ),
            )
            experiments.append(
                {
                    **({"spec": target["spec"]} if folder else {}),
                    "scenario": target["scenario"],
                    "operator": observation.operator,
                    "probe": selected_probe,
                    "oracle": {**oracle, "failure": selected.failure},
                }
            )
    return experiments


def _discover(
    settings: Any,
    specs: tuple[str, ...],
    steps: list[str],
    files: dict[str, bytes],
    *,
    folder: bool,
) -> tuple[list[tuple[str, dict[str, Any]]], list[dict[str, str]]]:
    if not isinstance(settings, dict) or settings.keys() - {
        "probe",
        "playwright",
        "http",
        "gauge_steps",
        "gauge",
        "locators",
        "inputs",
        "gauge_swaps",
        "comparisons",
    }:
        raise ValueError(
            "Discovery needs a [discovery] table with a fixture probe or HTTP targets"
        )
    probe = settings.get("probe")
    helpers = settings.get("playwright", [])
    gauge_steps_enabled = settings.get("gauge_steps", True)
    if type(gauge_steps_enabled) is not bool:
        raise ValueError("Discovery gauge_steps must be a boolean")
    configured = (
        (Operator.GAUGE_ARGUMENT, settings.get("gauge", [])),
        (Operator.PLAYWRIGHT_LOCATOR, settings.get("locators", [])),
        (Operator.PLAYWRIGHT_INPUT, settings.get("inputs", [])),
    )
    swaps = settings.get("gauge_swaps", [])
    comparisons = settings.get("comparisons", [])
    if any(
        not isinstance(items, list) or len(items) > MAX_PLANNED
        for items in (swaps, comparisons, *(items for _, items in configured))
    ):
        raise ValueError(
            "Discovery needs bounded lists of configured Gauge arguments and Playwright locators"
        )
    if not isinstance(helpers, list) or len(helpers) > MAX_PLANNED:
        raise ValueError("Discovery needs a bounded list of Playwright helpers")
    by_spec: dict[str, dict[str, tuple[str, ...]]] = {}
    for spec in specs:
        try:
            by_spec[spec] = gauge_steps(files[spec])
        except UnsupportedTestware as error:
            raise ValueError(f"{spec}: {error}") from error

    def selected_spec(declaration: dict[str, Any]) -> str:
        if not folder:
            return specs[0]
        member = declaration["spec"]
        scenario = declaration["scenario"]
        if (
            not isinstance(member, str)
            or not isinstance(scenario, str)
            or scenario not in by_spec.get(member, {})
        ):
            raise ValueError(
                "A discovered target must name a scenario in its selected spec"
            )
        return member

    experiments = []
    for declaration in _http_declarations(settings.get("http", []), folder=folder):
        spec = selected_spec(declaration)
        declaration.pop("spec", None)
        experiments.append((spec, declaration))
    for operator, items, keys in (
        (Operator.GAUGE_SWAP, swaps, {"next", "oracle"}),
        (Operator.PLAYWRIGHT_WEAKEN, comparisons, {"member", "scope", "probe"}),
    ):
        required = keys | {"scenario", "site"} | ({"spec"} if folder else set())
        for item in items:
            if (
                not isinstance(item, dict)
                or item.keys() != required
                or not isinstance(item["site"], str)
                or not isinstance(item["scenario"], str)
            ):
                raise ValueError(f"Invalid discovery target for {operator}")
            spec = selected_spec(item)
            declaration = {key: value for key, value in item.items() if key != "spec"}
            declaration["operator"] = operator
            if operator is Operator.GAUGE_SWAP:
                following = declaration.pop("next")
                if probe is None or not isinstance(following, str):
                    raise ValueError(
                        "Gauge swaps require a fixture probe and two step texts"
                    )
                declaration.update(
                    member=spec,
                    scope=item["scenario"],
                    replacement=following,
                    probe=probe,
                )
            experiments.append((spec, declaration))
    skipped: list[dict[str, str]] = []
    if probe is None:
        if helpers or any(items for _, items in configured) or not experiments:
            raise ValueError(
                "Discovery needs a fixture probe for testware or at least one HTTP target"
            )
        return experiments, skipped

    def collect(
        spec: str,
        scenario: str,
        operator: Operator,
        member: str,
        scope: str,
        sites: tuple[str, ...],
        reason: str,
    ) -> None:
        if len(experiments) + len(skipped) + max(1, len(sites)) > MAX_PLANNED:
            raise ValueError(
                "Discovery exceeds the plan limit. Use a smaller spec or fewer helpers"
            )
        if not sites:
            skipped.append(
                {
                    "scenario": scenario,
                    "operator": operator,
                    "member": member,
                    "scope": scope,
                    "reason": reason,
                    **({"spec": spec} if folder else {}),
                }
            )
        experiments.extend(
            (
                spec,
                {
                    "scenario": scenario,
                    "operator": operator,
                    "member": member,
                    "scope": scope,
                    "site": site,
                    "probe": probe,
                },
            )
            for site in sites
        )

    if gauge_steps_enabled:
        for spec, scenarios in by_spec.items():
            for scenario, scenario_steps in scenarios.items():
                unique = len(scenario_steps) == len(set(scenario_steps))
                collect(
                    spec,
                    scenario,
                    Operator.GAUGE_REMOVE,
                    spec,
                    scenario,
                    scenario_steps[1:] if unique else (),
                    "The first step is reserved for setup"
                    if unique
                    else "The scenario has duplicate step text",
                )

    for operator, items in configured:
        gauge = operator is Operator.GAUGE_ARGUMENT
        keys = (
            {"scenario", "site", "values"}
            | ({"argument", "original"} if gauge else {"member", "scope"})
            | ({"original"} if operator is Operator.PLAYWRIGHT_INPUT else set())
            | ({"spec"} if folder else set())
        )
        for item in items:
            if (
                not isinstance(item, dict)
                or not keys <= item.keys()
                or item.keys() - (keys | ({"oracle"} if gauge else set()))
            ):
                raise ValueError(
                    "Invalid configured Gauge argument or Playwright locator target"
                )
            spec = selected_spec(item)
            values = item["values"]
            if (
                not isinstance(values, list)
                or not 1 <= len(values) <= MAX_PLANNED - len(experiments) - len(skipped)
                or not all(isinstance(value, str) for value in values)
                or len(set(values)) != len(values)
                or not isinstance(item["site"], str)
                or not isinstance(item["scenario"], str)
                or item["scenario"] not in by_spec[spec]
            ):
                raise ValueError(
                    "Configured testware replacements need one known scenario and distinct, bounded string alternatives"
                )
            declaration = {
                key: value
                for key, value in item.items()
                if key not in {"spec", "values"}
            }
            if gauge:
                declaration.update(member=spec, scope=item["scenario"])
            experiments.extend(
                (
                    spec,
                    {
                        **declaration,
                        "operator": operator,
                        "probe": probe,
                        "replacement": value,
                    },
                )
                for value in values
            )

    bindings: set[tuple[str, str, str, str]] = set()
    for helper in helpers:
        if not isinstance(helper, dict) or helper.keys() != {
            "scenario",
            "member",
            "scope",
        } | ({"spec"} if folder else set()):
            raise ValueError(
                "Declare a scenario, member and scope for each Playwright helper and its spec for folder discovery"
            )
        spec = selected_spec(helper)
        scenarios = by_spec[spec]
        scenario, member, scope = (
            helper[key] for key in ("scenario", "member", "scope")
        )
        if (
            not all(isinstance(value, str) for value in (scenario, member, scope))
            or scenario not in scenarios
            or member not in steps
            or not scope.isidentifier()
        ):
            raise ValueError(
                "A discovered Playwright helper must bind to a declared scenario and step source"
            )
        binding = (spec, scenario, member, scope)
        if binding in bindings:
            raise ValueError("Duplicate Playwright discovery binding")
        bindings.add(binding)
        sites: tuple[str, ...] = ()
        reason = "No supported text assertion in the helper"
        if len(scenarios[scenario]) != len(set(scenarios[scenario])):
            reason = "The scenario has duplicate step text"
        else:
            try:
                sites = playwright_assertions(files[member], scope)
            except UnsupportedTestware as error:
                reason = str(error)
        collect(
            spec, scenario, Operator.PLAYWRIGHT_INVERT, member, scope, sites, reason
        )
    return experiments, skipped


def load_project(
    root: Path,
    config: str,
    *,
    extensions: OperatorRegistry | None = None,
    discover: bool = False,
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
            "spec_dir",
            "steps",
            "application",
            "experiments",
            "discovery",
            "limits",
            "thresholds",
        }:
            raise ValueError("Unknown campaign settings")
        if type(data["schema_version"]) is not int or data["schema_version"] != 1:
            raise ValueError("Unsupported campaign schema")
        spec_dir: str | None = None
        if "spec_dir" in data:
            spec_dir = data["spec_dir"]
            if not discover or "spec" in data or not isinstance(spec_dir, str):
                raise ValueError(
                    "Use either one spec or a spec_dir with discovery mode"
                )
            specs = spec_members(root, spec_dir)
        else:
            spec = data["spec"]
            if re.fullmatch(SPEC_PATTERN, spec) is None:
                raise ValueError(
                    "Only one spec and explicitly listed Python step files are supported"
                )
            specs = (spec,)
        steps = data["steps"]
        if (
            not isinstance(steps, list)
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
        members = ("manifest.json", *specs, *steps, html, api_source)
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
        discovery_skips = None
        if discover:
            candidates, discovery_skips = _discover(
                data.get("discovery"), specs, steps, files, folder=spec_dir is not None
            )
        else:
            experiments = data["experiments"]
            if (
                not isinstance(experiments, list)
                or not 1 <= len(experiments) <= MAX_PLANNED
            ):
                raise ValueError(
                    "The campaign needs a bounded list of declared experiments"
                )
            candidates = [(specs[0], item) for item in experiments]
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
        planned = []
        for spec, item in candidates:
            trial_fingerprint = (
                canonical_id([fingerprint, spec])
                if spec_dir is not None
                else fingerprint
            )
            trial = _trial(
                item,
                files,
                spec,
                api_source,
                trial_fingerprint,
                extensions,
                discover=discover,
            )
            if discovery_skips is not None and trial.unsupported is not None:
                discovery_skips.append(
                    {
                        **{
                            key: item[key]
                            for key in ("scenario", "operator", "member", "scope")
                        },
                        "reason": trial.unsupported,
                        **({"spec": spec} if spec_dir is not None else {}),
                    }
                )
            else:
                planned.append(trial)
                if trial.row.comparison is not None:
                    row = replace(
                        trial.row,
                        id=comparison_ids(trial.row.id)[1],
                        comparison=replace(trial.row.comparison, weakened=True),
                    )
                    planned.append(replace(trial, row=row))
            if len(planned) + len(discovery_skips or ()) > MAX_PLANNED:
                raise ValueError(
                    "Discovery exceeds the plan limit, including comparison arms"
                )
        if discovery_skips is not None and not planned:
            reasons = ", ".join(
                dict.fromkeys(item["reason"] for item in discovery_skips)
            )
            raise ValueError(f"Discovery found no eligible mutations ({reasons})")
        trials = tuple(sorted(planned, key=lambda item: item.row.id))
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
        specs,
        tuple(steps),
        html,
        api_source,
        api_path,
        files,
        limits,
        thresholds,
        fingerprint,
        trials,
        tuple(discovery_skips) if discovery_skips is not None else None,
        spec_dir,
    )
