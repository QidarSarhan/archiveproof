"""Exercise the composite action's real entry point without a runner."""

import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
import zipfile


REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tools/action.py"


class ActionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name).resolve()
        self.root = self.work / "-build's files"
        self.root.mkdir()
        self.summary = self.work / "summary.md"

    def archive(self, name, mode=0o644):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, "w") as z:
            entry = zipfile.ZipInfo("README")
            entry.create_system = 3
            entry.external_attr = (0o100000 | mode) << 16
            z.writestr(entry, b"demo")

    def invoke(self, files, code=0, deny="false", root=None):
        outputs = self.work / "outputs.txt"
        outputs.write_text("", encoding="utf-8")
        env = dict(os.environ, AP_ROOT=str(root or self.root), AP_FILES=files,
                   AP_DENY_EXEC=deny, GITHUB_STEP_SUMMARY=str(self.summary),
                   GITHUB_OUTPUT=str(outputs))
        self.summary.write_text("Earlier step\n", encoding="utf-8")
        result = subprocess.run([sys.executable, "-I", "-B", "-W", "error", str(SCRIPT)],
                                cwd=self.work, env=env, capture_output=True, text=True,
                                encoding="utf-8")
        self.assertEqual(result.returncode, code, result)
        self.assertEqual(result.stderr, "")
        lines = result.stdout.splitlines()
        self.assertTrue(lines)
        result_line, = outputs.read_text(encoding="utf-8").splitlines()
        self.assertEqual(result_line, "results=" + json.dumps(lines))
        summary = self.summary.read_text(encoding="utf-8")
        self.assertTrue(summary.startswith("Earlier step\n"))
        self.assertIn("ArchiveProof", summary)
        for line in lines:
            self.assertIn(line, summary)
        return lines

    def test_pass_and_windows_separators(self):
        self.archive("sub dir/-it's fine.zip")
        lines = self.invoke("sub dir\\-it's fine.zip\r\nsub dir/*.zip\r\n")
        self.assertEqual(len(lines), 1)
        self.assertIn("pass", lines[0])
        self.assertIn("sub dir/-it's fine.zip", lines[0])

    def test_patterns_are_case_sensitive_on_every_platform(self):
        self.archive("Build/pass.zip")
        self.archive("Build/blocked.ZIP", 0o666)
        self.assertEqual(self.invoke("Build/*.zip"), ['pass complete=true exit=0 "Build/pass.zip"'])
        self.assertEqual(self.invoke("build/*.zip", 1), ['No files matched "build/*.zip".'])

    def test_blocked(self):
        self.archive("bad.zip", 0o666)
        line, = self.invoke("bad.zip", 1)
        self.assertIn("blocked", line)
        self.assertIn("R004", line)

    def test_mixed_recursive_and_incomplete(self):
        self.archive("a.zip", 0o666)
        (self.root / "b.zip").write_bytes(b"broken")
        self.archive("sub/c.zip")
        lines = self.invoke("**/*.zip\n*.zip", 1)
        self.assertEqual(len(lines), 3)
        for line, token in zip(lines, ("blocked", "complete=false", "pass")):
            self.assertIn(token, line)

    def test_incomplete_alone(self):
        (self.root / "bad.zip").write_bytes(b"broken")
        self.assertIn("complete=false", self.invoke("bad.zip", 1)[0])

    def test_no_files(self):
        (self.root / "directory.zip").mkdir()
        for files in ("\n\r\n", "missing.*"):
            self.assertIn("no files matched", self.invoke(files, 1)[0].lower())

    def test_folder_named_like_an_archive_fails(self):
        self.archive("release/good.zip")
        (self.root / "release/bad.zip").mkdir()
        lines = self.invoke("release/*.zip", 1)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("error complete=false") and "bad.zip" in lines[0], lines)
        self.assertEqual(lines[1], 'pass complete=true exit=0 "release/good.zip"')

    def test_every_pattern_must_match(self):
        self.archive("good.zip")
        self.assertEqual(self.invoke("good.zip\nforgotten*.whl", 1), [
            'No files matched "forgotten*.whl".', 'pass complete=true exit=0 "good.zip"'])
        self.assertEqual(self.invoke("good.zip\n::warning::x", 1)[0][:7], "Invalid")
        self.assertEqual(self.invoke("good.zip\n#<b>&", 1)[0],
                         'No files matched "\\u0023\\u003cb\\u003e\\u0026".')

    def test_exec_policy(self):
        self.archive("run.zip", 0o755)
        self.invoke("run.zip")
        self.assertIn("R004", self.invoke("run.zip", 1, "true")[0])
        self.invoke("run.zip", 1, "yes; echo injected")

    def test_paths_outside_root_are_rejected_even_with_a_match(self):
        self.archive("ok.zip")
        for path in ("../*.zip", "a/../../x", "/etc/*.zip", r"C:\temp\x.zip",
                     r"C:x.zip", r"\\host\share\*.zip", r"\rooted.zip", "x:stream"):
            with self.subTest(path=path):
                self.invoke("ok.zip\n" + path, 1)
        self.invoke("ok.zip", 1, root=r"\\host\share")

    def test_untrusted_text_is_data(self):
        name = "-$(touch INJECTED) 'quote' ##[warning] & echo hi.zip"
        self.archive(name)
        line, = self.invoke(name)
        self.assertIn("pass", line)
        self.assertNotIn("##[", line)
        self.assertFalse((self.work / "INJECTED").exists())
        self.assertFalse((self.root / "INJECTED").exists())

    @unittest.skipIf(os.name == "nt", "Windows disallows control characters and double quotes")
    def test_newline_and_quote_are_one_rejected_scanner_input(self):
        self.archive('bad"\n::warning::oops<em>.zip')
        line, = self.invoke("*.zip", 1)
        self.assertIn(r"\n", line)
        self.assertNotIn("::warning::", line)
        self.assertNotIn("<em>", line)
        self.assertIn("complete=false", line)

    def test_no_link_traversal(self):
        self.archive("ok.zip")
        outside = self.work / "other"
        outside.mkdir()
        (outside / "bad.zip").write_bytes(b"broken")
        try:
            (self.root / "link").symlink_to(outside, target_is_directory=True)
        except OSError as error:
            self.skipTest(str(error))
        lines = self.invoke("link/*.zip", 1)
        self.assertNotIn("bad.zip", "\n".join(lines))

    def test_hostile_label_round_trips_without_workflow_commands(self):
        describe = runpy.run_path(str(SCRIPT))["describe"]
        name = 'a"\r\n::error::oops\n##[warning]<em>&.zip'
        report = dict(status="error", complete=False, exit_code=253,
                      error="INVALID_INPUT", findings=[])
        line = describe(name, report)
        self.assertEqual(len(line.splitlines()), 1)
        for token in ("::", "##[", "<em>", "&"):
            self.assertNotIn(token, line)
        self.assertEqual(json.loads(line[line.index('"'):line.rindex('"') + 1]), name)

    def test_real_checkout_fixtures(self):
        demo = REPO / "skills/archiveproof/assets/demo"
        self.invoke("sample-base*.zip", deny="true", root=demo)
        lines = self.invoke("sample-baseline.zip\nsample-flagged.zip", 1, root=demo)
        self.assertEqual(lines, [
            'pass complete=true exit=0 "sample-baseline.zip"',
            'blocked complete=true exit=4 "sample-flagged.zip" R004',
        ])

    def test_only_env_receives_inputs(self):
        action = (REPO / "action.yml").read_text(encoding="utf-8")
        for key in ("files", "root", "deny-exec"):
            self.assertIn("inputs." + key, action)
        self.assertNotIn("$"+"{{", action.split("run:", 1)[1])
        self.assertIn("GITHUB_ACTION_PATH", action)
        self.assertIn("python -I", action)
