"""Plan one byte-preserving edit in the supported Gauge and Playwright subsets."""

import ast
import hashlib
import io
import json
import re
import tokenize
from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import cast

from .identity import canonical_id
from .workspace import SOURCE_LIMIT, relative_member


class Operator(StrEnum):
    GAUGE_REMOVE = "gauge.step.remove"
    GAUGE_ARGUMENT = "gauge.arg.replace"
    GAUGE_SWAP = "gauge.step.swap_adjacent"
    PLAYWRIGHT_REMOVE = "python.pw.action.remove"
    PLAYWRIGHT_INVERT = "python.pw.assert.invert"
    PLAYWRIGHT_LOCATOR = "python.pw.assert.locator.replace"
    PLAYWRIGHT_INPUT = "python.pw.input.replace"
    PLAYWRIGHT_WEAKEN = "python.pw.assert.weaken"


GAUGE_OPERATORS = {Operator.GAUGE_REMOVE, Operator.GAUGE_ARGUMENT, Operator.GAUGE_SWAP}


class UnsupportedTestware(ValueError):
    """The declared site is outside the unambiguous supported grammar."""


@dataclass(frozen=True)
class Target:
    operator: Operator
    member: str
    scope: str
    site: str
    replacement: str | None = None
    argument: int | None = None
    original: str | None = None


@dataclass(frozen=True)
class Plan:
    target: Target
    line: int
    start: int
    end: int
    original: bytes
    replacement: bytes
    before: str
    after: str
    scenario_line: int | None
    assertion_line: int | None = None

    @property
    def id(self) -> str:
        target = asdict(self.target)
        if self.target.argument is None and self.target.original is None:
            del target["argument"], target["original"]
        return canonical_id([1, target, self.before, self.after, self.start, self.end])


def _hash(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


_TITLE = r"[\w](?:[\w .-]*[\w.-])?"
_STEP_TEXT = re.compile(r"[\w .!?(),:\x27-]+")
_STATIC_ARGUMENT = re.compile(r'"((?:[^"\\\r\n]|\\[^\r\n])*)"')
_GAUGE_REPLACEMENT = re.compile(r"[\w .,!?:-]+")
_GAUGE_ESCAPE = re.compile(r"\\(.)")
_ESCAPED_TEXT = {"n": "\n", "t": "\t"}
_TAGS = re.compile(r"tags ?:", re.IGNORECASE)
_NON_PROSE = re.compile(r'[#*|]|"""|```|~~~|table\s*:|(?:-+|=+|_+)\Z', re.IGNORECASE)
_EXTRA_LINE_SEPARATORS = "\x85\u2028\u2029"
_GAUGE_LINE_LIMIT = 64 * 1024


def _gauge_arguments(step: str) -> list[re.Match[str]]:
    if not step or step != step.strip() or not (step[0].isalnum() or step[0] == '"'):
        raise UnsupportedTestware("Unsupported Gauge step syntax")
    arguments = []
    index = 0
    while index < len(step):
        if step[index] == '"':
            literal = _STATIC_ARGUMENT.match(step, index)
            if literal is None:
                raise UnsupportedTestware("Unterminated Gauge static argument")
            arguments.append(literal)
            index = literal.end()
        else:
            text = _STEP_TEXT.match(step, index)
            if text is None:
                raise UnsupportedTestware("Unsupported Gauge step syntax")
            index = text.end()
    return arguments


def gauge_argument(step: str, index: int | None = None) -> tuple[int, int, str]:
    """Return the content span and Gauge value of the selected argument."""
    arguments = _gauge_arguments(step)
    if index is None:
        if len(arguments) != 1:
            raise UnsupportedTestware("Gauge replacement requires one literal argument")
        index = 0
    if type(index) is not int or not 0 <= index < len(arguments):
        raise UnsupportedTestware("Gauge argument index is outside the selected step")
    argument = arguments[index]
    value = _GAUGE_ESCAPE.sub(
        lambda match: _ESCAPED_TEXT.get(match[1], match[1]), argument[1]
    )
    return argument.start(1), argument.end(1), value


def gauge_step_signature(step: str) -> str:
    """Map the raw Gauge hook text to the Python registry's static placeholders."""
    return _STATIC_ARGUMENT.sub("{}", step)


def _check_gauge_line_size(size: int, terminated: bool, line: int) -> None:
    # Gauge's scanner needs space for a newline or the end-of-input check.
    maximum = _GAUGE_LINE_LIMIT if terminated else _GAUGE_LINE_LIMIT - 1
    if size > maximum:
        raise UnsupportedTestware(f"Gauge line {line} exceeds the 64 KiB scanner limit")


def _gauge_scenarios(
    source: str,
) -> dict[str, tuple[int, list[tuple[int, int, str, str]]]]:
    scenarios: dict[str, tuple[int, list[tuple[int, int, str, str]]]] = {}
    steps: list[tuple[int, int, str, str]] = []
    title = False
    tagged = False
    continued = False
    offset = 0
    lines = source.split("\n")
    for line, raw in enumerate(lines, 1):
        if line < len(lines):
            raw += "\n"
        size = len(raw.encode())
        _check_gauge_line_size(size, raw.endswith("\n"), line)
        body = raw.rstrip("\r\n")
        text = body.strip()
        if not text:
            continued = False
        elif not title and re.fullmatch(rf"# {_TITLE}", body):
            title = True
        elif title and re.fullmatch(rf"## {_TITLE}", body):
            name = body[3:]
            if name in scenarios or (scenarios and not steps):
                raise UnsupportedTestware("Duplicate or empty Gauge scenario")
            steps = []
            scenarios[name] = (line, steps)
            tagged = continued = False
        elif scenarios and body.startswith("* "):
            if continued:
                # Deleting this step could make the next line part of the tag list.
                raise UnsupportedTestware(
                    f"Unfinished Gauge tag list before step on line {line}"
                )
            step = body[2:]
            try:
                _gauge_arguments(step)
            except UnsupportedTestware as error:
                raise UnsupportedTestware(f"{error} on line {line}") from error
            steps.append((line, offset, raw, step))
        elif title and _TAGS.match(text):
            if tagged:
                raise UnsupportedTestware(f"Duplicate Gauge tags on line {line}")
            tagged = True
            continued = text.endswith(",")
        elif title and not _NON_PROSE.match(text):
            if continued and body[0] not in " \t":
                raise UnsupportedTestware(
                    f"Indent the Gauge tag continuation on line {line}"
                )
            continued = continued and text.endswith(",")
        else:
            raise UnsupportedTestware(f"Unsupported Gauge spec syntax on line {line}")
        offset += size

    if not scenarios or not steps:
        raise UnsupportedTestware("Missing or empty Gauge scenario")
    return scenarios


def gauge_selection(source: bytes, scenario: str) -> tuple[int, tuple[str, ...]]:
    scenarios = _gauge_scenarios(_decode(source, gauge=True))
    if scenario not in scenarios:
        raise UnsupportedTestware("The selected Gauge scenario is missing")
    heading, steps = scenarios[scenario]
    return heading, tuple(step[3] for step in steps)


def gauge_steps(source: bytes) -> dict[str, tuple[str, ...]]:
    return {
        scenario: tuple(step[3] for step in steps)
        for scenario, (_, steps) in _gauge_scenarios(
            _decode(source, gauge=True)
        ).items()
    }


def _gauge_edit(source: str, target: Target) -> tuple[int, int, int, bytes, int]:
    scenarios = _gauge_scenarios(source)
    if target.scope not in scenarios:
        raise UnsupportedTestware("The selected Gauge scenario is missing")
    heading, steps = scenarios[target.scope]
    matches = [step for step in steps if step[3] == target.site]
    if len(matches) != 1:
        raise UnsupportedTestware("Gauge step must select one exact occurrence")
    line, offset, raw, step = matches[0]
    if target.operator is Operator.GAUGE_REMOVE:
        if len(steps) == 1:
            raise UnsupportedTestware("Gauge deletion would leave an empty scenario")
        return line, offset, offset + len(raw.encode()), b"", heading
    if target.operator is Operator.GAUGE_SWAP:
        index = steps.index(matches[0])
        if index == 0 or index + 1 == len(steps):
            raise UnsupportedTestware("Gauge swap needs two steps after setup")
        next_line, next_offset, next_raw, next_step = steps[index + 1]
        if (
            next_line != line + 1
            or next_step != target.replacement
            or sum(candidate[3] == next_step for candidate in steps) != 1
        ):
            raise UnsupportedTestware(
                "Gauge swap needs two distinct adjacent step lines"
            )
        first_body = raw.rstrip("\r\n")
        second_body = next_raw.rstrip("\r\n")
        separator = raw[len(first_body) :]
        _check_gauge_line_size(len((second_body + separator).encode()), True, line)
        _check_gauge_line_size(
            len((first_body + next_raw[len(second_body) :]).encode()),
            next_raw.endswith("\n"),
            next_line,
        )
        return (
            line,
            offset,
            next_offset + len(second_body.encode()),
            (second_body + separator + first_body).encode(),
            heading,
        )
    first, last, original = gauge_argument(step, target.argument)
    if target.argument is not None and target.original != original:
        raise UnsupportedTestware("Gauge argument disagrees with the declared original")
    replacement = target.replacement
    if (
        replacement is None
        or _GAUGE_REPLACEMENT.fullmatch(replacement) is None
        or replacement == original
    ):
        raise UnsupportedTestware("Gauge replacement requires one changed literal")
    start = offset + 2 + len(step[:first].encode())
    original_size = len(step[first:last].encode())
    replacement_bytes = replacement.encode()
    _check_gauge_line_size(
        len(raw.encode()) - original_size + len(replacement_bytes),
        raw.endswith("\n"),
        line,
    )
    return (
        line,
        start,
        start + original_size,
        replacement_bytes,
        heading,
    )


def _python_body(module: ast.Module, scope: str) -> list[ast.stmt]:
    imports, *definitions = module.body
    if not (
        isinstance(imports, ast.ImportFrom)
        and imports.module == "playwright.sync_api"
        and imports.level == 0
        and {(name.name, name.asname) for name in imports.names}
        == {("Page", None), ("expect", None)}
        and len(imports.names) == 2
        and len(definitions) == 1
    ):
        raise UnsupportedTestware("Expected a dedicated synchronous Playwright module")
    (function,) = definitions
    if not isinstance(function, ast.FunctionDef):
        raise UnsupportedTestware("Expected a synchronous Playwright function")
    args = function.args
    if (
        function.name != scope
        or function.decorator_list
        or function.type_params
        or (
            function.returns is not None
            and not (
                isinstance(function.returns, ast.Constant)
                and function.returns.value is None
            )
        )
        or args.posonlyargs
        or args.kwonlyargs
        or args.vararg
        or args.kwarg
        or args.defaults
        or len(args.args) != 1
        or args.args[0].arg != "page"
        or not isinstance(args.args[0].annotation, ast.Name)
        or args.args[0].annotation.id != "Page"
        or any(not isinstance(item, ast.Expr) for item in function.body)
    ):
        raise UnsupportedTestware("Expected an unaliased Page and straight-line calls")
    return function.body


def _locator(node: ast.expr) -> str | None:
    match node:
        case ast.Call(
            func=ast.Attribute(value=ast.Name(id="page"), attr="locator"),
            args=[ast.Constant(value=str() as selector)],
            keywords=[],
        ):
            return selector if selector else None
    return None


_TEXT_MATCHERS = {"to_have_text", "not_to_have_text"}
_MATCHER_ARGUMENT_TYPES: dict[str, tuple[type, ...]] = {
    "to_be_checked": (),
    "to_be_disabled": (),
    "to_be_enabled": (),
    "to_be_visible": (),
    "to_contain_text": (str,),
    "to_have_accessible_name": (str,),
    "to_have_attribute": (str, str),
    "to_have_count": (int,),
    "to_have_text": (str,),
    "to_have_value": (str,),
}
_INVERSE = {name: f"not_{name}" for name in _MATCHER_ARGUMENT_TYPES} | {
    f"not_{name}": name for name in _MATCHER_ARGUMENT_TYPES
}
_ID_SELECTOR = re.compile(r"#[a-zA-Z][a-zA-Z0-9_-]{0,79}")


def _matcher_arguments(method: str, args: list[ast.expr]) -> bool:
    name = method.removeprefix("not_")
    values = tuple(arg.value for arg in args if isinstance(arg, ast.Constant))
    if (
        len(values) != len(args)
        or tuple(map(type, values)) != _MATCHER_ARGUMENT_TYPES[name]
    ):
        return False
    if name == "to_have_count":
        return 0 <= cast(int, values[0]) <= 2**53 - 1
    if name == "to_have_attribute":
        return bool(values[0])
    return True


def _call_site(
    item: ast.stmt, *, allow_fill: bool = False
) -> tuple[Operator, str, ast.Attribute]:
    match item:
        case ast.Expr(
            value=ast.Call(func=ast.Attribute() as method, args=args, keywords=kw)
        ):
            if not kw or (
                len(kw) == 1
                and kw[0].arg == "timeout"
                and isinstance(kw[0].value, ast.Constant)
                and type(kw[0].value.value) is int
                and 0 < kw[0].value.value <= 15_000
            ):
                if method.attr == "click" and not args:
                    selector = _locator(method.value)
                    if selector:
                        return Operator.PLAYWRIGHT_REMOVE, selector, method
                if (
                    allow_fill
                    and method.attr == "fill"
                    and len(args) == 1
                    and isinstance(args[0], ast.Constant)
                    and isinstance(args[0].value, str)
                ):
                    selector = _locator(method.value)
                    if selector:
                        return Operator.PLAYWRIGHT_INPUT, selector, method
                match method.value:
                    case ast.Call(
                        func=ast.Name(id="expect"), args=[receiver], keywords=[]
                    ):
                        selector = _locator(receiver)
                        if (
                            method.attr in _INVERSE
                            and _matcher_arguments(method.attr, args)
                            and selector
                        ):
                            return Operator.PLAYWRIGHT_INVERT, selector, method
    raise UnsupportedTestware("Unknown action, receiver, argument or matcher")


def playwright_assertions(source: bytes, scope: str) -> tuple[str, ...]:
    try:
        module = ast.parse(_decode(source))
    except (SyntaxError, RecursionError) as error:
        raise UnsupportedTestware("The Playwright source cannot be parsed") from error
    if not module.body:
        raise UnsupportedTestware("Empty Playwright source")
    return tuple(
        dict.fromkeys(
            site
            for item in _python_body(module, scope)
            for operator, site, _ in [_call_site(item)]
            if operator is Operator.PLAYWRIGHT_INVERT
        )
    )


def _python_edit(
    source: str, target: Target
) -> tuple[int, int, int, bytes, int | None]:
    module = ast.parse(source)
    if not module.body:
        raise UnsupportedTestware("Empty Playwright source")
    body = _python_body(module, target.scope)
    sites = [
        (
            item,
            *_call_site(item, allow_fill=target.operator is Operator.PLAYWRIGHT_INPUT),
        )
        for item in body
    ]
    source_operator = target.operator
    if target.operator is Operator.PLAYWRIGHT_WEAKEN:
        source_operator = Operator.PLAYWRIGHT_INVERT
        if len(sites) != 1 or sites[0][3].attr != "to_have_text":
            raise UnsupportedTestware(
                "Assertion weakening needs a single exact text assertion"
            )
    if target.operator is Operator.PLAYWRIGHT_INPUT and (
        len(sites) != 2
        or sites[0][1] is not Operator.PLAYWRIGHT_INPUT
        or sites[1][1] is not Operator.PLAYWRIGHT_INVERT
        or sites[1][3].attr != "to_have_text"
        or sites[1][0].lineno != sites[1][0].end_lineno
    ):
        raise UnsupportedTestware(
            "Playwright input replacement needs one fill followed by one exact text assertion"
        )
    if target.operator is Operator.PLAYWRIGHT_LOCATOR:
        source_operator = Operator.PLAYWRIGHT_INVERT
        if (
            any(operator is not source_operator for _, operator, _, _ in sites)
            or target.replacement is None
            or _ID_SELECTOR.fullmatch(target.site) is None
            or _ID_SELECTOR.fullmatch(target.replacement) is None
            or target.replacement == target.site
        ):
            raise UnsupportedTestware(
                "Locator replacement requires distinct IDs in an assertion-only helper"
            )
    matches = [
        (item, method)
        for item, operator, site, method in sites
        if (operator, site) == (source_operator, target.site)
    ]
    if len(matches) != 1:
        raise UnsupportedTestware("Playwright site must select one exact occurrence")
    statement, method = matches[0]
    line = statement.lineno
    if (
        statement.end_lineno != line
        or method.end_lineno != line
        or method.end_col_offset is None
        or statement.end_col_offset is None
    ):
        raise UnsupportedTestware("The selected Playwright call must occupy one line")
    lines = source.encode().splitlines(keepends=True)
    offset = sum(map(len, lines[: line - 1]))
    raw = lines[line - 1]
    if (
        raw[: statement.col_offset] != b"    "
        or raw[statement.end_col_offset :].strip()
    ):
        raise UnsupportedTestware(
            "Expected a standalone call without a trailing comment"
        )
    if target.operator is Operator.PLAYWRIGHT_REMOVE:
        if len(body) == 1:
            raise UnsupportedTestware(
                "Playwright deletion would leave an empty function"
            )
        return line, offset, offset + len(raw), b"", None
    if target.operator in {Operator.PLAYWRIGHT_INPUT, Operator.PLAYWRIGHT_WEAKEN}:
        assert isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call)
        literal = statement.value.args[0]
        assert isinstance(literal, ast.Constant)
        if literal.value != target.original:
            raise UnsupportedTestware(
                "Playwright literal disagrees with the declared original"
            )
        if target.operator is Operator.PLAYWRIGHT_INPUT:
            replacement = target.replacement
            if (
                replacement is None
                or replacement == literal.value
                or len(replacement) > 160
                or (replacement and not replacement.isprintable())
                or literal.end_col_offset is None
                or _ID_SELECTOR.fullmatch(target.site) is None
            ):
                raise UnsupportedTestware(
                    "Playwright fill requires an ID and a distinct bounded text value"
                )
            return (
                line,
                offset + literal.col_offset,
                offset + literal.end_col_offset,
                json.dumps(replacement, ensure_ascii=False).encode(),
                sites[1][0].lineno,
            )
    if target.operator is Operator.PLAYWRIGHT_LOCATOR:
        if method.attr not in _TEXT_MATCHERS:
            raise UnsupportedTestware("Locator replacement requires a text assertion")
        assertion = method.value
        assert isinstance(assertion, ast.Call)
        locator = assertion.args[0]
        assert isinstance(locator, ast.Call)
        literal = locator.args[0]
        assert literal.end_col_offset is not None and target.replacement is not None
        return (
            line,
            offset + literal.col_offset,
            offset + literal.end_col_offset,
            f'"{target.replacement}"'.encode(),
            None,
        )
    end = offset + method.end_col_offset
    name = method.attr.encode()
    start = end - len(name)
    if source.encode()[start:end] != name:
        raise UnsupportedTestware("Unsupported Playwright matcher spelling")
    replacement = (
        "to_contain_text"
        if target.operator is Operator.PLAYWRIGHT_WEAKEN
        else _INVERSE[method.attr]
    )
    return line, start, end, replacement.encode(), None


def _decode(source: bytes, *, gauge: bool = False) -> str:
    if len(source) > SOURCE_LIMIT:
        raise UnsupportedTestware("Testware source exceeds the size limit")
    try:
        decoded = source.decode("utf-8")
    except UnicodeError as error:
        raise UnsupportedTestware("Testware source must be UTF-8") from error
    if "\r" in decoded.replace("\r\n", "") or any(
        (ord(char) < 32 and char not in "\t\r\n")
        or (not gauge and char in _EXTRA_LINE_SEPARATORS)
        for char in decoded
    ):
        raise UnsupportedTestware("Unsupported source line separators or control bytes")
    return decoded


def plan(target: Target, source: bytes) -> Plan:
    """Plan a single declared site, refusing ambiguous syntax and stale locations."""
    relative_member(target.member)
    if not isinstance(target.operator, Operator):
        raise UnsupportedTestware("Unknown operator")
    gauge = target.operator in GAUGE_OPERATORS
    if (
        not target.member.endswith(".spec" if gauge else ".py")
        or (
            target.replacement is not None
            and target.operator
            not in {
                Operator.GAUGE_ARGUMENT,
                Operator.GAUGE_SWAP,
                Operator.PLAYWRIGHT_LOCATOR,
                Operator.PLAYWRIGHT_INPUT,
            }
        )
        or (
            target.argument is not None
            and (
                target.operator is not Operator.GAUGE_ARGUMENT
                or type(target.argument) is not int
            )
        )
        or (
            target.operator is Operator.GAUGE_ARGUMENT
            and ((target.argument is None) != (target.original is None))
        )
        or (
            target.original is not None
            and (
                not isinstance(target.original, str)
                or target.operator
                not in {
                    Operator.GAUGE_ARGUMENT,
                    Operator.PLAYWRIGHT_INPUT,
                    Operator.PLAYWRIGHT_WEAKEN,
                }
            )
        )
    ):
        raise UnsupportedTestware("Invalid source type, size or replacement")
    try:
        decoded = _decode(source, gauge=gauge)
        if (
            not gauge
            and tokenize.detect_encoding(io.BytesIO(source).readline)[0] != "utf-8"
        ):
            raise UnsupportedTestware("Playwright source must declare UTF-8")
        line, start, end, replacement, context_line = (
            _gauge_edit(decoded, target) if gauge else _python_edit(decoded, target)
        )
        changed = source[:start] + replacement + source[end:]
        if gauge and len(changed) > SOURCE_LIMIT:
            raise UnsupportedTestware("Gauge variant exceeds the source size limit")
        if not gauge:
            compile(changed.decode("utf-8"), target.member, "exec", dont_inherit=True)
    except (UnicodeError, SyntaxError, RecursionError) as error:
        raise UnsupportedTestware(
            "The testware source or variant cannot be parsed"
        ) from error
    return Plan(
        target,
        line,
        start,
        end,
        source[start:end],
        replacement,
        _hash(source),
        _hash(changed),
        context_line if gauge else None,
        context_line if target.operator is Operator.PLAYWRIGHT_INPUT else None,
    )


def apply(edit: Plan, source: bytes) -> bytes:
    if _hash(source) != edit.before or plan(edit.target, source) != edit:
        raise ValueError("The plan does not match the source or declared site")
    return source[: edit.start] + edit.replacement + source[edit.end :]
