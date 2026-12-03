import json
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import cast
from unittest.mock import Mock, call, patch

from examples.nicegui_demo.__main__ import assertion_matches, browser_evidence
from examples.nicegui_demo.__main__ import main as demo_main
from mutant.browser_boundary import MAX_BODY
from mutant.cli import main
from mutant.nicegui import (
    LabelMutation,
    NiceGUIAdapter,
    Status,
    _candidate,
    _socket_connected,
)
from mutant.nicegui_plan import discover_labels
from mutant.project import Oracle

ORIGIN = "http://127.0.0.1:8000"
ENDPOINT = "ws://127.0.0.1:8000/_nicegui_ws/socket.io/"
QUERY = "?EIO=4&transport=websocket&client_id=synthetic"
MUTATION = LabelMutation(4, "Available items: 7", "Available items: 12")
ORIGINAL = '42["update",{"4":{"tag":"div","text":"Available items: 7"}}]'
CHANGED = '42["update",{"4":{"tag":"div","text":"Available items: 12"}}]'
DEMO = Path(__file__).resolve().parents[1] / "examples/nicegui_demo"


class NiceGUIDiscoveryTests(unittest.TestCase):
    def test_cli_and_demo_share_the_same_offline_plan(self) -> None:
        discovery = discover_labels(DEMO, "discovery.toml")
        self.assertEqual(len(discovery.entries), 4)
        self.assertEqual(
            {
                (row.scenario, discovery.mutations[row.id].replacement)
                for row in discovery.entries
            },
            {
                (scenario, value)
                for scenario in ("Visibility oracle", "Value oracle")
                for value in ("Available items: 0", "Available items: 12")
            },
        )
        self.assertTrue(
            all(mutation.element_id == 4 for mutation in discovery.mutations.values())
        )
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            general, example = directory / "general.json", directory / "example.json"
            self.assertEqual(
                main(
                    [
                        "plan",
                        "--discover",
                        "--project",
                        str(DEMO),
                        "--config",
                        "discovery.toml",
                        "--output",
                        str(general),
                    ]
                ),
                0,
            )
            self.assertEqual(
                demo_main(["plan", "--discover", "--output", str(example)]), 0
            )
            self.assertEqual(general.read_bytes(), example.read_bytes())
            data = json.loads(example.read_bytes())
            data["experiments"][0]["replacement"] = "Unlisted value"
            example.write_bytes(json.dumps(data).encode())
            with patch("examples.nicegui_demo.__main__.fixture") as fixture:
                self.assertEqual(
                    demo_main(
                        [
                            "run",
                            "--app-python",
                            "unused",
                            "--plan-file",
                            str(example),
                            "--output-dir",
                            str(directory / "run"),
                        ]
                    ),
                    2,
                )
            fixture.assert_not_called()
            self.assertFalse((directory / "run").exists())

    def test_allowlist_requires_distinct_printable_labels_and_safe_ids(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            copied = Path(work) / "nicegui_demo"
            shutil.copytree(DEMO, copied)
            config = copied / "discovery.toml"
            original = config.read_text(encoding="utf-8")
            self.assertEqual(
                discover_labels(copied, config.name).plan,
                discover_labels(DEMO, config.name).plan,
            )
            for before, after, reason in (
                (
                    '"Available items: 0", "Available items: 12"',
                    '"repeat", "repeat"',
                    "distinct texts",
                ),
                ('"Available items: 0", "Available items: 12"', "7", "distinct texts"),
                (
                    '"Available items: 0"',
                    '"Available items: 7"',
                    "distinct printable texts",
                ),
                (
                    '"Available items: 0"',
                    f'"{"x" * 512}"',
                    "Invalid declared Gauge oracle",
                ),
                ("element_id = 4", "element_id = true", "numeric NiceGUI element"),
                (
                    "element_id = 4",
                    'element_id = 4\nfield = "style"',
                    "Declare a NiceGUI label",
                ),
            ):
                with self.subTest(after=after):
                    config.write_text(
                        original.replace(before, after, 1), encoding="utf-8"
                    )
                    with self.assertRaisesRegex(ValueError, reason):
                        discover_labels(copied, config.name)


class PacketTests(unittest.TestCase):
    def test_only_the_text_token_changes(self):
        upstream = (
            '42["update", {"4": {"tag":"div","text":"Available items: \\u0037",'
            '"props":{"numeral":1.0e+02,"escaped":"\\u0061"}}, "5":null}]'
        )
        expected = upstream.replace(
            '"Available items: \\u0037"', '"Available items: 12"'
        )
        self.assertEqual(_candidate(upstream, MUTATION), (Status.APPLIED, expected))

    def test_binary_other_socket_message_and_other_target_pass(self):
        for packet in (
            ORIGINAL.encode(),
            "2",
            ORIGINAL.replace('"4"', '"5"'),
            ORIGINAL.replace('"div"', '"span"'),
            ORIGINAL.replace("7", "8"),
            ORIGINAL.replace('"update"', '"notify"'),
            ORIGINAL.replace("42[", "42/other,["),
            ORIGINAL.replace("42[", "421["),
        ):
            with self.subTest(packet=packet):
                self.assertEqual(_candidate(packet, MUTATION), (Status.NO_MATCH, None))

    def test_ambiguity_fails_closed(self):
        for packet in (
            ORIGINAL.replace('"tag":"div"', '"tag":"div","text":"other"'),
            ORIGINAL.replace(
                '"tag":"div"', '"tag":"div","note":"Available items: \\u0037"'
            ),
        ):
            self.assertEqual(
                _candidate(packet, MUTATION), (Status.AMBIGUOUS_MATCH, None)
            )

    def test_malformed_or_oversized_updates_fail_closed(self):
        for packet in (
            ORIGINAL[:-1],
            '42["update",null]',
            ORIGINAL.replace('"tag":"div"', '"tag":"div","other":NaN'),
            ORIGINAL + (" " * MAX_BODY),
        ):
            self.assertEqual(
                _candidate(packet, MUTATION), (Status.UNSUPPORTED_UPDATE, None)
            )

    def test_ack_requires_a_valid_default_namespace_session(self):
        self.assertTrue(_socket_connected('40{"sid":"synthetic-_12"}'))
        for message in (
            "40",
            '40{"sid":false}',
            '40{"sid":"x","sid":"y"}',
            "40{broken",
            '40/other,{"sid":"x"}',
        ):
            self.assertFalse(_socket_connected(message), message)


class RoutingTests(unittest.TestCase):
    def install(self, enabled=True):
        page = Mock(url="about:blank")
        context = Mock(pages=[page])
        adapter = NiceGUIAdapter(
            context, page, origin=ORIGIN, mutation=MUTATION, enabled=enabled
        )
        page.url = ORIGIN + "/"
        page.locator.return_value.count.return_value = 1
        page.locator.return_value.inner_text.return_value = "Available items: pending"
        url_match, route_handler = context.route_web_socket.call_args.args
        routed = Mock()
        route_handler(routed)
        handler = routed.connect_to_server.return_value.on_message.call_args.args[0]
        return adapter, url_match, routed, handler

    def test_exact_endpoint_and_direct_engine_io_websocket(self):
        _, match, _, _ = self.install()
        self.assertTrue(match(ENDPOINT + QUERY))
        for url in (
            ENDPOINT.replace(":8000", ":8001") + QUERY,
            ENDPOINT.replace("127.0.0.1", "127.0.0.1.example.org") + QUERY,
            ENDPOINT.replace("socket.io/", "socket.io/other") + QUERY,
            ENDPOINT + QUERY + "&EIO=4",
            ENDPOINT + QUERY + "&sid=polling",
            ENDPOINT + QUERY.replace("websocket", "polling"),
            ENDPOINT + QUERY + "#frame",
        ):
            self.assertFalse(match(url), url)

    def test_only_first_armed_matching_inbound_frame_can_change(self):
        ack = '40{"sid":"synthetic"}'
        for enabled, expected in ((True, CHANGED), (False, ORIGINAL)):
            adapter, _, route, inbound = self.install(enabled)
            inbound(ack)
            inbound(ORIGINAL)
            adapter.arm()
            inbound(b"binary")
            inbound(ORIGINAL)
            inbound(ORIGINAL)
            self.assertEqual(
                route.send.call_args_list,
                [
                    call(ack),
                    call(ORIGINAL),
                    call(b"binary"),
                    call(expected),
                    call(ORIGINAL),
                ],
            )
            route.on_message.assert_not_called()
            route.on_close.assert_not_called()

    def test_invalid_handshake_cannot_authorize_a_replacement(self):
        adapter, _, route, inbound = self.install()
        adapter.arm()
        inbound("40{broken")
        inbound(ORIGINAL)
        route.send.assert_called_with(ORIGINAL)

    def test_duplicate_dom_target_keeps_ambiguity_when_transport_is_healthy(self):
        for duplicate_before_arm in (True, False):
            adapter, _, route, inbound = self.install()
            locator = cast(Mock, adapter._page).locator.return_value
            inbound('40{"sid":"synthetic"}')
            if duplicate_before_arm:
                locator.count.return_value = 2
            adapter.arm()
            inbound(ORIGINAL)
            locator.count.return_value = 2
            with patch("playwright.sync_api.expect"):
                observation = adapter.observe()
            self.assertEqual(observation.status, Status.AMBIGUOUS_MATCH)
            self.assertEqual(observation.applications, 0 if duplicate_before_arm else 1)
            route.send.assert_called_with(ORIGINAL if duplicate_before_arm else CHANGED)


class ExampleEvidenceTests(unittest.TestCase):
    def test_right_step_alone_cannot_attribute_the_failure(self):
        oracle = Oracle(
            "The label shows seven",
            "step_impl/nicegui_steps.py",
            "seven_items",
            "Expected seven, observed twelve",
            23,
        )
        case = Path.cwd()
        stack = f'Traceback (most recent call last):\n  File "{case / oracle.member}", line 23, in seven_items\nAssertionError: {oracle.failure}\n'
        self.assertTrue(
            assertion_matches(oracle, case, oracle.step, oracle.failure, stack)
        )
        self.assertFalse(
            assertion_matches(
                oracle,
                case,
                oracle.step,
                oracle.failure,
                stack.replace("line 23", "line 24"),
            )
        )
        other_message = "Unrelated assertion failure"
        self.assertFalse(
            assertion_matches(
                oracle,
                case,
                oracle.step,
                other_message,
                stack.replace(oracle.failure, other_message),
            )
        )

    def test_untrusted_raw_browser_content_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Invalid NiceGUI browser evidence"):
            browser_evidence(
                b'{"status":"APPLIED","arbitrary_capture":"do not report"}', MUTATION
            )
