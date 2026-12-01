"""Negative cases for fixed local checkout input and HTTP controls."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import mock_open, patch

from mutant.browser_boundary import (
    MAX_BODY,
    is_fixture_read,
    validate_body,
    validate_metadata,
)
from mutant.workspace import (
    checked_directory,
    is_reparse,
    read_member,
    relative_member,
)

REPARSE_POINT_ATTRIBUTE = 0x0400


class ProjectFilesTests(unittest.TestCase):
    def test_reader_never_requests_an_unbounded_source_read(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "source.txt").write_bytes(b"fixture")
            opener = mock_open(read_data=b"fixture")
            with patch.object(Path, "open", opener):
                self.assertEqual(read_member(root, "source.txt", limit=8), b"fixture")
            opener.return_value.read.assert_called_once_with(9)

    def test_existing_reparse_point_is_rejected_even_with_an_ordinary_mode(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            directory = root / "directory"
            directory.mkdir()
            source = root / "source.txt"
            source.write_bytes(b"synthetic")
            lstat = Path.lstat

            def reparse_entry(path: Path) -> object:
                record = lstat(path)
                if path in {source, directory}:
                    return SimpleNamespace(
                        st_mode=record.st_mode,
                        st_nlink=record.st_nlink,
                        st_file_attributes=REPARSE_POINT_ATTRIBUTE,
                    )
                return record

            with patch.object(Path, "lstat", reparse_entry):
                with self.assertRaisesRegex(ValueError, "ordinary local directories"):
                    checked_directory(directory)
                with self.assertRaisesRegex(ValueError, "ordinary files without links"):
                    read_member(root, source.name)

    def test_special_components_and_directory_links_fail_closed(self) -> None:
        self.assertEqual(
            relative_member("X Files/Case X.txt"), Path("X Files/Case X.txt")
        )
        for name in (
            "",
            ".",
            "./a",
            "foo/",
            "foo /a",
            "folder/x\x01",
            "folder/file:stream",
            "folder/nul",
            "folder/a|b",
        ):
            with (
                self.subTest(name=name),
                self.assertRaisesRegex(ValueError, "portable relative path"),
            ):
                relative_member(name)
        self.assertFalse(is_reparse(SimpleNamespace()))
        self.assertFalse(is_reparse(SimpleNamespace(st_file_attributes=1)))
        self.assertTrue(
            is_reparse(SimpleNamespace(st_file_attributes=REPARSE_POINT_ATTRIBUTE))
        )
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            self.assertEqual(checked_directory(directory), directory)
            flat = directory / "child"
            flat.write_bytes(b"fixture")
            with self.assertRaisesRegex(ValueError, "ordinary local directories"):
                checked_directory(flat)
            with self.assertRaisesRegex(ValueError, "traversal component"):
                checked_directory(directory / "..")
            self.assertEqual(read_member(directory, "child", limit=7), b"fixture")
            with self.assertRaisesRegex(ValueError, "size limit"):
                read_member(directory, "child", limit=6)

    def test_traversal_absolute_paths_and_special_names_fail_before_open(self) -> None:
        for value in (
            "../escape",
            "/abs",
            "C:/file",
            "C:drive",
            "folder\\file",
            "a//b",
            "a/../b",
            "//server/share",
            "a/CON.txt",
            "a/file.",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                relative_member(value)
        self.assertEqual(
            relative_member("specs/checkout.spec"), Path("specs/checkout.spec")
        )

    def test_reads_only_regular_single_link_bounded_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            source = root / "input.txt"
            source.write_bytes(b"0123456789")
            self.assertEqual(read_member(root, "input.txt"), b"0123456789")
            with self.assertRaisesRegex(ValueError, "size limit"):
                read_member(root, "input.txt", limit=9)
            (root / ".work").mkdir()
            with self.assertRaisesRegex(ValueError, "ordinary files"):
                read_member(root, ".work")
            os.link(source, root / "duplicate.txt")
            with self.assertRaisesRegex(ValueError, "without links"):
                read_member(root, "input.txt")


class BrowserBoundaryTests(unittest.TestCase):
    def test_limit_and_metadata_boundaries(self) -> None:
        media = "application/json"

        def headers(size: int) -> dict[str, str]:
            return {
                "server": "fixture",
                "date": "fixed",
                "content-type": media,
                "content-length": str(size),
            }

        for size in (1, MAX_BODY):
            validate_metadata(200, headers(size), media, size)
            validate_body(b"x" * size, b"x" * size)
        for size in (0, MAX_BODY + 1):
            with (
                self.subTest(size=size),
                self.assertRaisesRegex(
                    ValueError, "Unexpected checkout response metadata"
                ),
            ):
                validate_metadata(200, headers(size), media, size)
        with self.assertRaisesRegex(
            ValueError, "Unexpected checkout response metadata"
        ):
            validate_metadata(200, headers(5), "text/html", 5)
        with self.assertRaisesRegex(ValueError, "Unexpected checkout response body"):
            validate_body(b"x" * (MAX_BODY + 1), b"x" * (MAX_BODY + 1))

    def test_permits_only_exact_bodyless_local_get(self) -> None:
        expected = "http://127.0.0.1:1234/api/summary"
        self.assertTrue(is_fixture_read(expected, "GET", None, expected))
        for url, method, body in (
            ("https://example.test/api/summary", "GET", None),
            ("http://127.0.0.1:1235/api/summary", "GET", None),
            (expected + "?other=1", "GET", None),
            (expected, "POST", None),
            (expected, "GET", b""),
            (expected, "GET", b"fixture-data"),
        ):
            with self.subTest(url=url, method=method, body=body):
                self.assertFalse(is_fixture_read(url, method, body, expected))

    def test_malformed_oversize_and_header_anomalies_are_rejected(self) -> None:
        data = b'{"total":90}'
        headers = {
            "server": "fixture",
            "date": "fixed",
            "content-type": "application/json",
            "content-length": str(len(data)),
        }
        validate_metadata(200, headers, "application/json", len(data))
        validate_body(data, data)
        for status, unexpected, size in (
            (302, headers, len(data)),
            (200, {**headers, "content-encoding": "gzip"}, len(data)),
            (200, {**headers, "set-cookie": "synthetic-only"}, len(data)),
            (200, {**headers, "content-length": str(MAX_BODY + 1)}, len(data)),
            (200, headers, MAX_BODY + 1),
        ):
            with (
                self.subTest(status=status, headers=unexpected),
                self.assertRaises(ValueError),
            ):
                validate_metadata(status, unexpected, "application/json", size)
        for invalid in (b"{broken}", b" " * (MAX_BODY + 1)):
            with self.subTest(size=len(invalid)), self.assertRaises(ValueError):
                validate_body(invalid, data)
