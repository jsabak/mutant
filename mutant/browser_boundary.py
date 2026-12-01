"""The narrow request and response contract for the synthetic checkout."""

from collections.abc import Mapping

MAX_BODY = 64 * 1024
_HEADERS = {"server", "date", "content-type", "content-length"}
DOCUMENT_HEADERS = {
    "content-security-policy": (
        "default-src 'none'; script-src 'unsafe-inline'; connect-src 'self'; "
        "worker-src 'none'; frame-src 'none'; form-action 'none'; "
        "base-uri 'none'; frame-ancestors 'none'"
    ),
    "x-dns-prefetch-control": "off",
}


def is_fixture_read(
    url: str, method: str, body: bytes | None, expected_url: str
) -> bool:
    return url == expected_url and method == "GET" and body is None


def validate_metadata(
    status: int, headers: Mapping[str, str], content_type: str, expected_size: int
) -> None:
    if (
        status != 200
        or set(headers) != _HEADERS
        or not 0 < expected_size <= MAX_BODY
        or headers.get("content-type") != content_type
        or headers.get("content-length") != str(expected_size)
    ):
        raise ValueError("Unexpected checkout response metadata")


def validate_body(observed: bytes, expected: bytes) -> None:
    if len(observed) > MAX_BODY or observed != expected:
        raise ValueError("Unexpected checkout response body")
