"""Exercise the CLI with live Windows directory junctions."""

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1] / "skills/archiveproof"
SCRIPT = SKILL / "scripts/archiveproof.py"
BASELINE = SKILL / "assets/demo/sample-baseline.zip"


@unittest.skipUnless(os.name == "nt", "Requires Windows directory junctions")
class WindowsJunctionTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.base = Path(workspace.name).resolve()
        (self.base / "root").mkdir()

    def junction(self, link, target):
        # Only fixed relative names go through cmd, even if TEMP contains metacharacters.
        result = subprocess.run(
            ["cmd", "/d", "/c", "mklink", "/J", link, target],
            cwd=self.base, capture_output=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        path = self.base / link
        self.addCleanup(path.rmdir)
        self.assertEqual(path.lstat().st_reparse_tag, stat.IO_REPARSE_TAG_MOUNT_POINT)

    def scan(self, root, name):
        return subprocess.run(
            [sys.executable, "-I", SCRIPT, "scan", "--root", root, "--json", "--", name],
            cwd=self.base, capture_output=True, text=True, encoding="utf-8", timeout=15,
        )

    def check_rejection(self, target, root, name):
        archive = self.base / target / "sample.zip"
        shutil.copyfile(BASELINE, archive)
        control = self.scan(target, archive.name)
        self.assertEqual(control.returncode, 0, (control.stdout, control.stderr))
        # A broken link or a missing file would also give INVALID_INPUT.
        self.assertTrue((self.base / root / name).samefile(archive))
        result = self.scan(root, name)
        self.assertEqual(result.returncode, 253, (result.stdout, result.stderr))
        self.assertEqual(result.stderr, "INVALID_INPUT\n")
        self.assertEqual(json.loads(result.stdout), {
            "schema_version": "1", "format": None, "status": "error", "complete": False,
            "findings": [], "error": "INVALID_INPUT", "exit_code": 253,
        })

    def test_junction_as_root(self):
        self.junction("alias", "root")
        self.check_rejection("root", "alias", "sample.zip")

    def test_parent_junction_to_outside_root(self):
        (self.base / "outside").mkdir()
        self.junction(r"root\out", "outside")
        self.check_rejection("outside", "root", "out/sample.zip")

    def test_nested_junction_to_in_root_archive(self):
        (self.base / "root/deep").mkdir()
        (self.base / "root/store").mkdir()
        self.junction(r"root\deep\inner", r"root\store")
        self.check_rejection("root/store", "root", "deep/inner/sample.zip")

    def test_two_junctions_in_one_path(self):
        (self.base / "root/deep").mkdir()
        (self.base / "root/store").mkdir()
        self.junction(r"root\deep\inner", r"root\store")
        self.junction(r"root\first", r"root\deep")
        self.check_rejection("root/store", "root", "first/inner/sample.zip")

    def test_loop_back_to_root(self):
        self.junction(r"root\back", "root")
        self.check_rejection("root", "root", "back/back/sample.zip")
