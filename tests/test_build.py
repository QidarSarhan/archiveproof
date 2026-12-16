"""Drift checks, release bundle contents, and installed CLI smoke tests."""

import hashlib
import io
import json
import os
import posixpath
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "tools/build.py"
BUILDER = runpy.run_path(str(BUILD))
BUNDLE = "archiveproof-skill.zip"
MEMBERS = [
    "archiveproof/SKILL.md",
    "archiveproof/agents/openai.yaml",
    "archiveproof/assets/demo/sample-baseline.zip",
    "archiveproof/assets/demo/sample-flagged.zip",
    "archiveproof/docs/schema.json",
    "archiveproof/references/input-format.md",
    "archiveproof/references/limits.md",
    "archiveproof/references/rules.md",
    "archiveproof/scripts/archiveproof.py",
]


class BuildTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        for name in MEMBERS:
            relative = Path("skills") / name
            self.copy_source(relative)
        for name in ("tools/build.py", "tests/test_facts.py", "product.json", "SECURITY.md",
                     "docs/README.md.in", "docs/README.ar.md.in"):
            self.copy_source(Path(name))

    def copy_source(self, relative):
        target = self.root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)

    def invoke(self, script, *args):
        return subprocess.run(
            [sys.executable, "-I", str(script), *args],
            cwd=self.root, capture_output=True, text=True, encoding="utf-8",
            timeout=30,
        )

    def build(self, mode):
        return self.invoke(self.root / "tools/build.py", mode)

    def bundle(self):
        result = self.build("--dist")
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.root / "dist" / BUNDLE

    def test_check_succeeds_without_creating_dist(self):
        result = self.build("--check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.root / "dist").exists())

    def test_fixture_drift_blocks_dist(self):
        fixture = self.root / "skills/archiveproof/assets/demo/sample-flagged.zip"
        fixture.write_bytes(fixture.read_bytes() + b"drift")
        result = self.build("--dist")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("fixture drift", result.stderr)
        self.assertFalse((self.root / "dist").exists())

    def test_facts_drift_blocks_check(self):
        path = self.root / "product.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["facts"]["rules"]["value"] += 1
        path.write_text(json.dumps(manifest), encoding="utf-8")
        result = self.build("--check")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("test_rule_contract_agrees", result.stderr)

    def test_oversized_fixture_read_is_bounded(self):
        name = "assets/demo/sample-baseline.zip"
        fixture = self.root / "skills/archiveproof" / name
        original = fixture.read_bytes()
        real_open = Path.open

        class BoundedFixture(io.BytesIO):
            def read(self, count=-1):
                if count != len(original) + 1:
                    raise AssertionError(f"unexpected fixture read size: {count}")
                return super().read(count)

        def open_fixture(path, *args, **kwargs):
            if path == fixture:
                return BoundedFixture(original + b"oversized")
            return real_open(path, *args, **kwargs)

        with patch.object(Path, "open", open_fixture):
            with self.assertRaisesRegex(ValueError, "fixture drift"):
                BUILDER["read_skill"](self.root)

    def test_oversized_build_sources_are_rejected(self):
        for name in ("skills/archiveproof/SKILL.md", "product.json", "SECURITY.md",
                     "tests/test_facts.py"):
            with self.subTest(name=name):
                source = self.root / name
                original = source.read_bytes()
                with source.open("ab") as stream:
                    stream.write(b" " * 1_048_576)
                result = self.build("--check")
                source.write_bytes(original)
                label = name.split("skills/archiveproof/")[-1]
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertEqual(result.stderr, f"build: source too large: {label}\n")

    def test_fact_test_exceptions_use_one_build_diagnostic(self):
        path = self.root / "tests/test_facts.py"
        for source in (
            b"def broken(:\n",
            b'raise RuntimeError("synthetic\\nmultiline error")\n',
            b'import unittest\n'
            b'class ContractFacts(unittest.TestCase):\n'
            b'    def test_broken(self):\n'
            b'        raise RuntimeError("synthetic error")\n',
        ):
            for mode in ("--check", "--dist"):
                with self.subTest(source=source, mode=mode):
                    path.write_bytes(source)
                    result = self.build(mode)
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertEqual(result.stderr, "build: fact tests failed to run\n")
                    self.assertFalse((self.root / "dist").exists())

    def test_commented_scope_does_not_hide_visible_drift(self):
        path = self.root / "SECURITY.md"
        original = path.read_text(encoding="utf-8").rstrip()
        intro, scope = original.rsplit("\n\n", 1)
        path.write_text(
            f"{intro}\n\n<!--\n{scope}\n-->\n\n"
            "The `scan` and `demo` commands bypass the local input opener.\n",
            encoding="utf-8",
        )
        result = self.build("--check")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("test_current_scanner_scope_is_documented", result.stderr)

    def test_commented_agent_settings_do_not_hide_drift(self):
        path = self.root / "skills/archiveproof/agents/openai.yaml"
        original = path.read_text(encoding="utf-8")
        for setting, replacement in (
            ("allow_implicit_invocation: false", "allow_implicit_invocation: true"),
            ('default_prompt: "Use $archiveproof to scan this selected release archive."',
             'default_prompt: "Use a different prompt."'),
        ):
            with self.subTest(setting=setting):
                self.assertIn(setting, original)
                path.write_text(
                    original.replace(setting, f"{replacement}\n  # {setting}"),
                    encoding="utf-8",
                )
                result = self.build("--check")
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("test_metadata_agrees", result.stderr)

    def test_bundle_has_exact_skill_contents(self):
        extra = self.root / "skills/archiveproof/scratch.txt"
        extra.write_bytes(b"unrelated synthetic file")
        with zipfile.ZipFile(self.bundle()) as archive:
            self.assertEqual(archive.namelist(), MEMBERS)
            for entry in archive.infolist():
                self.assertEqual(entry.date_time, (1980, 1, 1, 0, 0, 0))
                self.assertEqual(entry.create_system, 3)
                self.assertEqual(entry.external_attr >> 16, 0o100644)
                self.assertEqual(entry.compress_type, zipfile.ZIP_STORED)
                self.assertEqual(
                    archive.read(entry), (self.root / "skills" / entry.filename).read_bytes()
                )

    def test_bundle_stable_after_mtime_change(self):
        first = self.bundle().read_bytes()
        os.utime(self.root / "skills/archiveproof/SKILL.md", (1_000_000_000,) * 2)
        self.assertEqual(self.bundle().read_bytes(), first)

    def test_checksum_matches_bundle(self):
        bundle = self.bundle()
        digest = hashlib.sha256(bundle.read_bytes()).hexdigest()
        self.assertEqual(
            bundle.with_name("SHA256SUMS").read_bytes(),
            f"{digest}  {BUNDLE}\n".encode("ascii"),
        )

    def test_oversized_previous_zip_preserves_release(self):
        bundle = self.bundle()
        checksum = bundle.with_name("SHA256SUMS")
        original = checksum.read_bytes()
        limit = BUILDER["MAX_PREVIOUS_BYTES"]
        with bundle.open("r+b") as stream:
            stream.truncate(limit + 1)
        result = self.build("--dist")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(f"previous ZIP too large (limit {limit} bytes)", result.stderr)
        self.assertEqual(bundle.stat().st_size, limit + 1)
        self.assertEqual(checksum.read_bytes(), original)
        self.assertEqual(set(bundle.parent.iterdir()), {bundle, checksum})

    def test_backup_bounds_growth_after_size_check(self):
        previous = self.root / "previous.zip"
        backup = self.root / "backup.zip"
        previous.write_bytes(b"1234")
        copy = BUILDER["backup_previous"]
        real_open = os.open

        def grow(path, flags):
            with previous.open("ab") as stream:
                stream.write(b"5")
            return real_open(path, flags)

        with patch.dict(copy.__globals__, MAX_PREVIOUS_BYTES=4):
            copy(previous, backup)
            self.assertEqual(backup.read_bytes(), b"1234")
            backup.unlink()
            with patch.object(os, "open", grow), self.assertRaisesRegex(ValueError, "too large"):
                copy(previous, backup)
            self.assertLessEqual(backup.stat().st_size, 4)

    def test_readmes_share_examples_and_references(self):
        result = self.invoke(self.root / "tools/build.py")
        self.assertEqual(result.returncode, 0, result.stderr)
        english, arabic = [
            (self.root / name).read_text(encoding="utf-8")
            for name in ("README.md", "README.ar.md")
        ]
        self.assertIn("العربية", english)
        self.assertIn("فحص", arabic)
        commands = re.findall(r"^python3 -I .+$", english, re.M)
        self.assertEqual(len(commands), 4)
        self.assertEqual(commands, re.findall(r"^python3 -I .+$", arabic, re.M))
        for token in ("ZIP", "TAR", "wheel", "Python 3.11", "R004", "253", "254", "255",
                      "references/rules.md", "references/limits.md", "docs/schema.json"):
            self.assertIn(token, arabic)

    def test_scan_prerequisite_precedes_example_in_both_languages(self):
        BUILDER["generate_readmes"](self.root)
        for name in ("README.md", "README.ar.md"):
            text = (self.root / name).read_text(encoding="utf-8")
            self.assertLess(text.index("release/bundle.zip"), text.index("scan --root release"))

    def test_readme_generation_rejects_linked_template_and_output(self):
        target = self.root / "other"
        target.write_bytes(b"original")
        for name in ("README.md", "docs/README.ar.md.in"):
            path = self.root / name
            if path.exists():
                path.unlink()
            try:
                path.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            with self.assertRaises(OSError):
                BUILDER["generate_readmes"](self.root)
            self.assertEqual(target.read_bytes(), b"original")
            path.unlink()

    def test_checksum_publish_failure_preserves_previous_pair(self):
        dist = self.root / "dist"
        bundle = dist / BUNDLE
        checksum = dist / "SHA256SUMS"
        files = BUILDER["read_skill"](self.root)
        write_dist = BUILDER["write_dist"]
        real_replace = Path.replace

        def replace(path, target):
            if target == checksum:
                raise PermissionError("synthetic locked checksum")
            return real_replace(path, target)

        with patch.object(Path, "replace", replace):
            with self.assertRaisesRegex(PermissionError, "locked checksum"):
                write_dist(self.root, files)
        self.assertFalse(bundle.exists())
        self.assertFalse(checksum.exists())

        write_dist(self.root, files)
        previous = bundle.read_bytes(), checksum.read_bytes()
        files["SKILL.md"] += b"\nUpdated release instructions.\n"
        with patch.object(Path, "replace", replace):
            with self.assertRaisesRegex(PermissionError, "locked checksum"):
                write_dist(self.root, files)
        self.assertEqual((bundle.read_bytes(), checksum.read_bytes()), previous)

    def test_installed_reference_resolves_to_bundled_schema(self):
        reference = "archiveproof/references/input-format.md"
        with zipfile.ZipFile(self.bundle()) as archive:
            text = archive.read(reference).decode("utf-8")
            link = re.search(r"\[JSON Schema\]\(([^)]+)\)", text)
            self.assertIsNotNone(link)
            target = posixpath.normpath(posixpath.join(posixpath.dirname(reference), link[1]))
            bundled = archive.read(target)
            self.assertEqual(bundled, (ROOT / "skills/archiveproof/docs/schema.json").read_bytes())

    def test_installed_demo_from_bundle(self):
        installed = self.root / "installed"
        with zipfile.ZipFile(self.bundle()) as archive:
            self.assertEqual(archive.namelist(), MEMBERS)
            for name in MEMBERS:
                target = installed / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(name))
        script = installed / "archiveproof/scripts/archiveproof.py"
        for stage, status, code, rules in (
            ("flagged", "blocked", 4, ["R004"]),
            ("baseline", "pass", 0, []),
        ):
            with self.subTest(stage=stage):
                result = self.invoke(script, "demo", "--stage", stage, "--json")
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual(result.stderr, "")
                report = json.loads(result.stdout)
                self.assertEqual(report["status"], status)
                self.assertTrue(report["complete"])
                self.assertEqual(report["exit_code"], code)
                self.assertEqual([item["rule_id"] for item in report["findings"]], rules)

    def test_skill_file_hard_link_is_rejected(self):
        source = self.root / "skills/archiveproof/SKILL.md"
        target = self.root / "outside-skill.md"
        source.rename(target)
        os.link(target, source)
        with self.assertRaisesRegex(OSError, "unexpected link count"):
            BUILDER["read_skill"](self.root)

    def test_skill_file_symlink_is_rejected(self):
        source = self.root / "skills/archiveproof/SKILL.md"
        target = self.root / "outside-skill.md"
        source.rename(target)
        try:
            source.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(OSError):
            BUILDER["read_skill"](self.root)
