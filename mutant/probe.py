"""Describe one bounded inbound JSON field and its browser observation."""

import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from .browser_boundary import MAX_BODY
from .identity import canonical_id

HTTP_REPLACE = "behavior.http.json.replace"
HTTP_SWAP = "behavior.http.json.swap"
HTTP_OPERATORS = {HTTP_REPLACE, HTTP_SWAP}
JsonValue = int | str | bool | list[Any]


def fixture_path(path: str) -> str:
    if (
        not isinstance(path, str)
        or re.fullmatch(r"/[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*", path) is None
    ):
        raise ValueError("The fixture API must have an exact simple absolute URL path")
    return path


def loopback_origin(value: str) -> str:
    port = urlsplit(value).port
    if not port or value != f"http://127.0.0.1:{port}":
        raise ValueError(
            "The synthetic application must have an exact IPv4 loopback origin"
        )
    return value


def strict_object(data: bytes) -> dict[str, Any]:
    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        fields = dict(pairs)
        if len(pairs) != len(fields):
            raise ValueError("Duplicate JSON field")
        return fields

    def reject(value: str) -> None:
        raise ValueError("Non-finite JSON value")

    def integer(value: str) -> int:
        if value == "-0":
            raise ValueError(
                "Negative zero cannot be preserved by integer serialization"
            )
        return int(value)

    if not 0 < len(data) <= MAX_BODY:
        raise ValueError("Malformed or oversized JSON response")
    try:
        value = json.loads(
            data.decode("utf-8"),
            object_pairs_hook=unique,
            parse_constant=reject,
            parse_int=integer,
        )
    except (UnicodeError, RecursionError) as error:
        raise ValueError("Malformed JSON response") from error
    if not isinstance(value, dict):
        raise ValueError("The response must be a JSON object")
    return value


@dataclass(frozen=True)
class Probe:
    field: str
    locator: str
    original: JsonValue
    changed: JsonValue
    display: list[str] | None = None

    def __post_init__(self) -> None:
        if (
            not isinstance(self.field, str)
            or re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{0,63}", self.field) is None
            or not isinstance(self.locator, str)
            or re.fullmatch(r"#[a-zA-Z][a-zA-Z0-9_-]{0,79}", self.locator) is None
            or type(self.original) is not type(self.changed)
        ):
            raise ValueError(
                "Expected distinct safe integers or same-type JSON values, one top-level field and an ID locator"
            )
        if isinstance(self.original, list) and isinstance(self.changed, list):
            self._validate_swap(self.original, self.changed)
            if self.display is None:
                raise ValueError(
                    "An HTTP array swap requires two rendered order observations"
                )
        elif (
            not all(_supported_scalar(value) for value in (self.original, self.changed))
            or self.original == self.changed
        ):
            raise ValueError(
                "Expected distinct safe integers, bounded strings, or booleans"
            )
        if self.display is not None and (
            not isinstance(self.display, list)
            or len(self.display) != 2
            or not all(_display_text(text) for text in self.display)
            or self.display[0] == self.display[1]
        ):
            raise ValueError("Expected two distinct bounded rendered text observations")

    @staticmethod
    def _validate_swap(original: list[Any], changed: list[Any]) -> tuple[int, int]:
        if not 2 <= len(original) == len(changed) <= 100:
            raise ValueError("An HTTP array swap requires 2 to 100 items")
        before = [canonical_id(item) for item in original]
        after = [canonical_id(item) for item in changed]
        indices = [
            index
            for index, (left, right) in enumerate(zip(before, after, strict=True))
            if left != right
        ]
        if len(indices) != 2:
            raise ValueError(
                "An HTTP array swap must exchange exactly two distinct items"
            )
        left, right = indices
        if before[left] != after[right] or before[right] != after[left]:
            raise ValueError("An HTTP array swap must preserve both items")
        return left, right

    @property
    def operator(self) -> str:
        return HTTP_SWAP if isinstance(self.original, list) else HTTP_REPLACE

    def observation(self, enabled: bool) -> int | str:
        if self.display is not None:
            return self.display[1 if enabled else 0]
        value = self.changed if enabled else self.original
        if isinstance(value, bool):
            return "true" if value else "false"
        assert isinstance(value, (int, str))
        return value

    def replacement(self, normal: bytes) -> bytes:
        content = strict_object(normal)
        actual = content.get(self.field)
        if type(actual) is not type(self.original) or canonical_id(
            actual
        ) != canonical_id(self.original):
            raise ValueError(
                "The fixture field disagrees with the declared original value"
            )
        if isinstance(actual, list) and isinstance(self.changed, list):
            left, right = self._validate_swap(actual, self.changed)
            actual[left], actual[right] = actual[right], actual[left]
        else:
            content[self.field] = self.changed
        replacement = (
            json.dumps(
                content, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            )
            + "\n"
        ).encode("utf-8")
        if len(replacement) > MAX_BODY:
            raise ValueError("The changed body exceeds the allowed size")
        return replacement


def _display_text(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) <= 160
        and (not value or value.isprintable())
    )


def _supported_scalar(value: object) -> bool:
    if isinstance(value, bool):
        return True
    if isinstance(value, int):
        return abs(value) <= 2**53 - 1
    return _display_text(value)
