"""Filesystem boundaries for the local input opener."""

import os
import runpy
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "skills/archiveproof/scripts/archiveproof.py"
RUNTIME = runpy.run_path(str(SCRIPT))
open_local_input = RUNTIME["open_local_input"]
InvalidInput = RUNTIME["InvalidInput"]


class InputBoundaryTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.base = Path(workspace.name).resolve()
        self.root = self.base / "root"
        self.root.mkdir()
        self.file = self.root / "sample.zip"
        self.file.touch()

    def test_rejects_untrusted_path_syntax_before_opening(self):
        folder = self.root / "sub"
        folder.mkdir()
        (folder / self.file.name).touch()
        invalid_paths = (
            "", ".", "..", "../outside.zip", r"..\outside.zip",
            "sub/../sample.zip", "sub/./sample.zip", "sub//sample.zip",
            "sample.zip/", "/sample.zip", r"\sample.zip", "C:sample.zip",
            r"C:\sample.zip", r"\\server\share\sample.zip",
            r"\\?\C:\sample.zip", r"\\.\NUL", "sample.zip:stream",
            "sample.zip\0", "sample.zip.", "sample.zip ",
            "NUL.zip", "LPT\u00b2.zip",
        )
        with mock.patch.object(os, "open") as open_file:
            for relative_file in invalid_paths:
                with self.subTest(relative_file=relative_file):
                    with self.assertRaisesRegex(InvalidInput, "^INVALID_INPUT$"):
                        open_local_input(self.root, relative_file)
            open_file.assert_not_called()

    def test_rejects_network_and_parent_traversing_roots(self):
        inspect = mock.Mock(
            side_effect=AssertionError("root syntax reached filesystem inspection")
        )
        with mock.patch.dict(open_local_input.__globals__, {"_inspect_path": inspect}):
            for root in (r"\\server\share", "//server/share", self.root / ".." / "root"):
                with self.subTest(root=root), self.assertRaises(InvalidInput):
                    open_local_input(root, "sample.zip")
        inspect.assert_not_called()

    def make_symlink(self, link, target, directory=False):
        try:
            link.symlink_to(target, target_is_directory=directory)
        except OSError as error:
            if os.name == "nt" and getattr(error, "winerror", None) == 1314:
                self.skipTest("Creating a symbolic link requires Windows privileges")
            raise

    def test_rejects_in_root_and_outside_file_symlinks(self):
        outside = self.base / "outside.zip"
        outside.touch()
        for name, target in (("inside.zip", self.file), ("outside.zip", outside)):
            with self.subTest(name=name):
                self.make_symlink(self.root / name, target)
                with self.assertRaises(InvalidInput):
                    open_local_input(self.root, name)

    def test_rejects_directory_symlinks_in_root_and_relative_path(self):
        alias = self.base / "alias"
        self.make_symlink(alias, self.root, directory=True)
        for root, relative_file in ((alias, "sample.zip"), (self.base, "alias/sample.zip")):
            with self.subTest(root=root, relative_file=relative_file):
                with self.assertRaises(InvalidInput):
                    open_local_input(root, relative_file)

    def test_rejects_both_names_of_hard_linked_file(self):
        alias = self.root / "alias.zip"
        os.link(self.file, alias)
        for path in (self.file, alias):
            with self.subTest(path=path):
                with self.assertRaises(InvalidInput):
                    open_local_input(self.root, path.name)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "Requires FIFO support")
    def test_rejects_fifo_before_opening(self):
        fifo = self.root / "pipe.zip"
        os.mkfifo(fifo)
        with mock.patch.object(os, "open") as open_file:
            with self.assertRaises(InvalidInput):
                open_local_input(self.root, fifo.name)
            open_file.assert_not_called()

    def test_rejects_reparse_attributes_even_on_regular_file(self):
        info = SimpleNamespace(
            st_mode=stat.S_IFREG,
            st_nlink=1,
            st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT,
        )
        with mock.patch.object(os, "fstat", return_value=info):
            with self.assertRaises(InvalidInput):
                open_local_input(self.root, self.file.name)

    def test_rejects_unverifiable_or_nonregular_descriptor(self):
        for info in (
            SimpleNamespace(st_mode=stat.S_IFREG),
            SimpleNamespace(st_mode=stat.S_IFREG, st_nlink=0),
            SimpleNamespace(st_mode=stat.S_IFREG, st_nlink=2),
            SimpleNamespace(st_mode=stat.S_IFREG, st_nlink=1, st_ino=0),
            SimpleNamespace(st_mode=stat.S_IFDIR, st_nlink=1),
        ):
            with self.subTest(info=info):
                with mock.patch.object(os, "fstat", return_value=info) as fstat:
                    with mock.patch.object(os, "fdopen") as fdopen:
                        with self.assertRaises(InvalidInput):
                            open_local_input(self.root, self.file.name)
                        fdopen.assert_not_called()
                descriptor, = fstat.call_args.args
                with self.assertRaises(OSError):
                    os.fstat(descriptor)

    def test_rejects_descriptor_for_a_different_regular_file(self):
        other = self.root / "other.zip"
        other.touch()
        real_open = os.open
        with mock.patch.object(os, "open", side_effect=lambda path, flags: real_open(other, flags)):
            with self.assertRaises(InvalidInput):
                open_local_input(self.root, self.file.name)

