"""One-shot incoming label text replacement for a local NiceGUI WebSocket."""

import hashlib
import json
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs, urlsplit

from .browser_boundary import MAX_BODY
from .probe import loopback_origin, strict_object

if TYPE_CHECKING:
    from playwright.sync_api import (
        BrowserContext,
        Frame,
        Page,
        WebSocket,
        WebSocketRoute,
    )

OPERATOR = "behavior.nicegui.label.replace"
OPERATOR_VERSION = 1
SOCKET_PATH = "/_nicegui_ws/socket.io/"
_JSON_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')
_UPDATE = re.compile(r'42\[\s*"update"\s*[,\]]')


class Status(StrEnum):
    PASSTHROUGH = "PASSTHROUGH"
    APPLIED = "APPLIED"
    NO_MATCH = "NO_MATCH"
    AMBIGUOUS_MATCH = "AMBIGUOUS_MATCH"
    TRANSPORT_ERROR = "TRANSPORT_ERROR"
    UNSUPPORTED_UPDATE = "UNSUPPORTED_UPDATE"
    UNCONFIRMED_DELIVERY = "UNCONFIRMED_DELIVERY"


@dataclass(frozen=True)
class LabelMutation:
    element_id: int
    original: str
    replacement: str

    def __post_init__(self) -> None:
        if (
            type(self.element_id) is not int
            or not 0 <= self.element_id <= 2**31 - 1
            or any(
                not isinstance(text, str)
                or not 1 <= len(text) <= 512
                or not text.isprintable()
                for text in (self.original, self.replacement)
            )
            or self.original == self.replacement
        ):
            raise ValueError(
                "Declare one numeric NiceGUI element ID and two distinct printable texts"
            )

    @property
    def locator(self) -> str:
        return f"#ng-{self.element_id}"


@dataclass(frozen=True)
class Observation:
    status: Status
    matches: int = 0
    applications: int = 0
    upstream_sha256: str | None = None
    forwarded_sha256: str | None = None
    observed_text: str | None = None


class _DuplicateField(ValueError):
    pass


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise _DuplicateField
    return fields


def _nonfinite(_constant: str) -> None:
    raise ValueError("Non-finite JSON value")


def _socket_connected(message: str) -> bool:
    if not message.startswith("40{") or len(message) > 160:
        return False
    try:
        ack = strict_object(message[2:].encode())
    except ValueError:
        return False
    sid = ack.get("sid")
    return (
        ack.keys() == {"sid"}
        and isinstance(sid, str)
        and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", sid) is not None
    )


def _candidate(
    message: str | bytes, mutation: LabelMutation
) -> tuple[Status, str | None]:
    if not isinstance(message, str) or _UPDATE.match(message) is None:
        return Status.NO_MATCH, None
    try:
        if len(message) > MAX_BODY or len(message.encode("utf-8")) > MAX_BODY:
            return Status.UNSUPPORTED_UPDATE, None
        packet = json.loads(
            message[2:], object_pairs_hook=_unique, parse_constant=_nonfinite
        )
    except _DuplicateField:
        return Status.AMBIGUOUS_MATCH, None
    except (ValueError, RecursionError):
        return Status.UNSUPPORTED_UPDATE, None
    if len(packet) != 2 or not isinstance(packet[1], dict):
        return Status.UNSUPPORTED_UPDATE, None
    element = packet[1].get(str(mutation.element_id))
    if (
        not isinstance(element, dict)
        or element.get("tag") != "div"
        or element.get("text") != mutation.original
    ):
        return Status.NO_MATCH, None

    # Keep every character outside the selected string token unchanged, including
    # unrelated numeric lexemes and escapes. Refuse packets with duplicate text.
    tokens = [
        match
        for match in _JSON_STRING.finditer(message)
        if json.loads(match[0]) == mutation.original
    ]
    if len(tokens) != 1:
        return Status.AMBIGUOUS_MATCH, None
    start, end = tokens[0].span()
    changed = (
        message[:start]
        + json.dumps(mutation.replacement, ensure_ascii=False)
        + message[end:]
    )
    if len(changed.encode("utf-8")) > MAX_BODY:
        return Status.UNSUPPORTED_UPDATE, None
    return Status.APPLIED, changed


class NiceGUIAdapter:
    """Observe the first eligible update after arming, then leave later updates alone."""

    def __init__(
        self,
        context: "BrowserContext",
        page: "Page",
        *,
        origin: str,
        mutation: LabelMutation,
        enabled: bool,
    ) -> None:
        if (
            context.pages != [page]
            or page.url != "about:blank"
            or type(enabled) is not bool
        ):
            raise ValueError(
                "Install on the sole blank page in a fresh synchronous context"
            )
        self._context = context
        self._page = page
        self._origin = loopback_origin(origin)
        self._endpoint = "ws://" + self._origin.removeprefix("http://") + SOCKET_PATH
        self._mutation = mutation
        self._enabled = enabled
        self._armed = False
        self._finished = False
        self._ready = False
        self._connected = False
        self._failed = False
        self._before: str | None = None
        self._result = Observation(Status.NO_MATCH)
        context.on("page", lambda _: self._transport_failed())
        page.on("frameattached", lambda _: self._transport_failed())
        page.on("framenavigated", self._navigation)
        page.on("close", lambda _: self._transport_failed())
        page.on("websocket", self._watch)
        context.route_web_socket(self._matches_url, self._route)

    def _matches_url(self, url: str) -> bool:
        endpoint, separator, query = url.partition("?")
        if (
            endpoint != self._endpoint
            or not separator
            or "#" in query
            or len(query) > 4096
        ):
            return False
        try:
            params = parse_qs(query, keep_blank_values=True, max_num_fields=24)
        except ValueError:
            return False
        return (
            params.get("EIO") == ["4"]
            and params.get("transport") == ["websocket"]
            and "sid" not in params
        )

    def _watch(self, socket: "WebSocket") -> None:
        if self._matches_url(socket.url):
            socket.on("socketerror", lambda _: self._transport_failed())
            socket.on("close", lambda _: self._transport_failed())

    def _navigation(self, frame: "Frame") -> None:
        if self._armed and frame == self._page.main_frame:
            self._transport_failed()

    def _transport_failed(self) -> None:
        self._failed = True

    def _route(self, browser: "WebSocketRoute") -> None:
        from playwright.sync_api import Error

        try:
            upstream = browser.connect_to_server()
        except Error:
            self._transport_failed()
            return
        # Playwright forwards browser-to-server messages and closes automatically.
        # Register an incoming message handler only on the first, selected socket.
        if self._connected or self._context.pages != [self._page]:
            self._transport_failed()
            return
        self._connected = True
        upstream.on_message(lambda message: self._incoming(browser, message))

    def _incoming(self, browser: "WebSocketRoute", message: str | bytes) -> None:
        from playwright.sync_api import Error

        if isinstance(message, str):
            if _socket_connected(message):
                self._ready = True
            elif message.startswith(("41", "44")) or message == "1":
                self._transport_failed()
        outgoing = message
        if (
            self._armed
            and not self._finished
            and self._ready
            and not self._failed
            and self._result.status is Status.NO_MATCH
            and self._context.pages == [self._page]
        ):
            status, changed = _candidate(message, self._mutation)
            if changed is not None and self._before is None:
                self._result = Observation(Status.UNCONFIRMED_DELIVERY, matches=1)
            elif changed is not None and isinstance(message, str):
                outgoing = changed if self._enabled else message
                self._result = Observation(
                    status if self._enabled else Status.PASSTHROUGH,
                    1,
                    int(self._enabled),
                    hashlib.sha256(message.encode()).hexdigest(),
                    hashlib.sha256(outgoing.encode()).hexdigest(),
                )
            elif status is not Status.NO_MATCH:
                self._result = Observation(status)
        try:
            browser.send(outgoing)
        except Error:
            self._transport_failed()

    def arm(self) -> None:
        """Open the one-shot window immediately before the action that triggers the update."""
        if self._armed or self._finished:
            raise ValueError("A NiceGUI adapter can be armed once")
        url = urlsplit(self._page.url)
        if f"{url.scheme}://{url.netloc}" != self._origin or self._context.pages != [
            self._page
        ]:
            raise ValueError("Arm the sole page on the configured loopback origin")
        locator = self._page.locator(self._mutation.locator)
        count = locator.count()
        if count > 1:
            self._result = Observation(Status.AMBIGUOUS_MATCH)
        elif count == 1:
            before = locator.inner_text(timeout=1_000)
            if before not in {self._mutation.original, self._mutation.replacement}:
                self._before = before
        self._armed = True

    def observe(self, *, timeout_ms: int = 2_500) -> Observation:
        """Close the window with display evidence. Call before the business assertion."""
        from playwright.sync_api import Error, expect

        if (
            not self._armed
            or self._finished
            or type(timeout_ms) is not int
            or not 1 <= timeout_ms <= 10_000
        ):
            raise ValueError("Observe once after arming, with a timeout of 1–10000 ms")
        expected = (
            self._mutation.replacement if self._enabled else self._mutation.original
        )
        locator = self._page.locator(self._mutation.locator)
        observed = None
        ambiguous_dom = False
        lookup_failed = False
        try:
            if not self._failed and self._result.status in {
                Status.NO_MATCH,
                Status.APPLIED,
                Status.PASSTHROUGH,
            }:
                expect(locator.first).to_have_text(
                    re.compile(f"^{re.escape(expected)}$"),
                    use_inner_text=True,
                    timeout=timeout_ms,
                )
                ambiguous_dom = locator.count() > 1
                if (
                    not ambiguous_dom
                    and locator.is_visible()
                    and locator.inner_text(timeout=250) == expected
                ):
                    observed = expected
        except AssertionError:
            try:
                ambiguous_dom = locator.count() > 1
            except Error:
                lookup_failed = True
        except Error:
            lookup_failed = True
        self._finished = True
        result = self._result
        status = result.status
        if self._failed or not self._ready or self._context.pages != [self._page]:
            status = Status.TRANSPORT_ERROR
        elif ambiguous_dom:
            status = Status.AMBIGUOUS_MATCH
        elif lookup_failed or (
            status in {Status.APPLIED, Status.PASSTHROUGH} and observed is None
        ):
            status = Status.UNCONFIRMED_DELIVERY
        return Observation(
            status,
            result.matches,
            result.applications,
            result.upstream_sha256,
            result.forwarded_sha256,
            observed,
        )
