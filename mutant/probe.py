"""Describe one bounded inbound integer field and its browser observation."""

import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from .browser_boundary import MAX_BODY

HTTP_REPLACE = "behavior.http.json.replace"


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

    if not 0 < len(data) <= MAX_BODY:
        raise ValueError("Malformed or oversized JSON response")
    try:
        value = json.loads(
            data.decode("utf-8"), object_pairs_hook=unique, parse_constant=reject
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
    original: int
    changed: int

    def __post_init__(self) -> None:
        if (
            not isinstance(self.field, str)
            or re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{0,63}", self.field) is None
            or not isinstance(self.locator, str)
            or re.fullmatch(r"#[a-zA-Z][a-zA-Z0-9_-]{0,79}", self.locator) is None
            or type(self.original) is not int
            or type(self.changed) is not int
            or self.original == self.changed
            or any(abs(value) > 2**53 - 1 for value in (self.original, self.changed))
        ):
            raise ValueError(
                "Expected distinct safe integers, one top-level field and an ID locator"
            )

    def replacement(self, normal: bytes) -> bytes:
        content = strict_object(normal)
        actual = content.get(self.field)
        if type(actual) is not int or actual != self.original:
            raise ValueError(
                "The fixture field disagrees with the declared original integer"
            )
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
