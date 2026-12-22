"""Offline checks for the installed CLI's source and release archives."""

import importlib.metadata
import json
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/archiveproof"


class PackagingTests(unittest.TestCase):
    def test_package_uses_scanner_version_and_entry_point(self):
        config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        project = config["project"]
        self.assertEqual(project["dependencies"], [])
        self.assertEqual(project["requires-python"], ">=3.11")
        self.assertNotIn("version", project)
        scanner = "archiveproof.scripts.archiveproof"
        self.assertEqual(project["scripts"]["archiveproof"], scanner + ":main")
        dynamic = config["tool"]["setuptools"]["dynamic"]
        self.assertEqual(dynamic["version"]["attr"], scanner + ".VERSION")

    def test_built_distributions_pass_default_policy(self):
        try:
            version = importlib.metadata.version("setuptools")
        except importlib.metadata.PackageNotFoundError:
            self.skipTest("setuptools build backend unavailable")
        if int(version.split(".")[0]) < 77:
            self.skipTest("requires setuptools >= 77 to build distributions")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            for name in ("skills", "tools", "tests", "docs"):
                shutil.copytree(ROOT / name, root / name, ignore=shutil.ignore_patterns("__pycache__"))
            for name in ("pyproject.toml", "MANIFEST.in", "LICENSE", "README.md", "README.ar.md",
                         "SECURITY.md", "CHANGELOG.md", "action.yml", "product.json"):
                shutil.copyfile(ROOT / name, root / name)
            dist = root / "dist"
            dist.mkdir()
            built = subprocess.run(
                [sys.executable, "-I", "-c", "from setuptools import build_meta as b\n"
                 "b.build_sdist('dist')\nb.build_wheel('dist')"],
                cwd=root, capture_output=True, timeout=120,
            )
            self.assertEqual(built.returncode, 0, built.stderr)
            wheel, = dist.glob("*.whl")
            sdist, = dist.glob("*.tar.gz")
            with zipfile.ZipFile(wheel) as archive:
                for name in ("scripts/archiveproof.py", "assets/demo/sample-baseline.zip",
                             "assets/demo/sample-flagged.zip"):
                    self.assertEqual(archive.read("archiveproof/" + name), (SKILL / name).read_bytes())
            for path in (wheel, sdist):
                with self.subTest(artifact=path.name):
                    scan = subprocess.run(
                        [sys.executable, "-I", SKILL / "scripts/archiveproof.py",
                         "scan", "--root", dist, "--json", "--", path.name],
                        cwd=root, capture_output=True, timeout=30,
                    )
                    self.assertEqual(scan.returncode, 0, (scan.stderr, scan.stdout))
                    self.assertTrue(json.loads(scan.stdout)["complete"])
