"""Local input handling with synthetic files."""

import os
import runpy
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "skills/archiveproof/scripts/archiveproof.py"
RUNTIME = runpy.run_path(str(SCRIPT))
open_local_input = RUNTIME["open_local_input"]
InvalidInput = RUNTIME["InvalidInput"]


class LocalInputTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name).resolve()

    def test_open_nested_file_as_binary_with_descriptor_metadata(self):
        payload = b"synthetic\x00\xff"
        folder = self.root / "nested"
        folder.mkdir()
        (folder / "sample.zip").write_bytes(payload)
        paths = ["nested/sample.zip"]
        if os.name == "nt":
            paths.append(r"nested\sample.zip")
        for relative_file in paths:
            with self.subTest(relative_file=relative_file):
                stream, info = open_local_input(self.root, relative_file)
                with stream:
                    self.assertFalse(stream.writable())
                    self.assertEqual(info.st_size, len(payload))
                    self.assertEqual(info.st_nlink, 1)
                    self.assertEqual(stream.read(), payload)
                self.assertTrue(stream.closed)

    @unittest.skipUnless(os.name == "posix", "Requires literal backslashes in filenames")
    def test_backslash_does_not_select_a_different_file(self):
        folder = self.root / "nested"
        folder.mkdir()
        (folder / "sample.zip").write_bytes(b"nested")
        (self.root / r"nested\sample.zip").write_bytes(b"literal")
        with self.assertRaisesRegex(InvalidInput, "^INVALID_INPUT$"):
            open_local_input(self.root, r"nested\sample.zip")

    def test_missing_file_uses_fixed_diagnostic(self):
        with self.assertRaisesRegex(InvalidInput, "^INVALID_INPUT$"):
            open_local_input(self.root, "missing.zip")

    def test_directory_is_not_an_input_file(self):
        (self.root / "folder.zip").mkdir()
        with self.assertRaises(InvalidInput):
            open_local_input(self.root, "folder.zip")

    def test_root_and_intermediate_component_must_be_directories(self):
        regular_file = self.root / "regular"
        regular_file.touch()
        for root, relative_file in (
            (regular_file, "sample.zip"),
            (self.root / "missing", "sample.zip"),
            (self.root, "regular/sample.zip"),
        ):
            with self.subTest(root=root, relative_file=relative_file):
                with self.assertRaises(InvalidInput):
                    open_local_input(root, relative_file)

