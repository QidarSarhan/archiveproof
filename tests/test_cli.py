"""CLI contract checks with bounded synthetic archives."""

import contextlib
import io
import json
import os
import runpy
import stat
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "skills/archiveproof/scripts/archiveproof.py"
RUNTIME = runpy.run_path(str(SCRIPT))
main = RUNTIME["main"]
USAGE_TEXT = f"INVALID_USAGE\n{RUNTIME['USAGE_HINT']}\n"
INPUT_TEXT = f"INVALID_INPUT\n{RUNTIME['INPUT_HINT']}\n"


def usage_text(options):
    # Machine-readable and quiet modes keep the bare code.
    machine = {"--json", "--ndjson", "--quiet"}.intersection(options)
    return "INVALID_USAGE\n" if machine else USAGE_TEXT


class CliTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name).resolve()

    def invoke(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(list(args))
        return code, stdout.getvalue(), stderr.getvalue()

    def scan(self, relative_file, *options):
        return self.invoke("scan", "--root", str(self.root), *options, relative_file)

    def make_zip(self, members, filename="sample.zip", payload=b"synthetic"):
        with zipfile.ZipFile(self.root / filename, "w") as archive:
            for name, mode in members:
                entry = zipfile.ZipInfo(name)
                entry.create_system = 3
                entry.external_attr = (stat.S_IFREG | mode) << 16
                archive.writestr(entry, payload)
        return filename

    def make_tar(self, *, corrupt=False):
        path = self.root / "sample.tar"
        with tarfile.open(path, "w", format=tarfile.USTAR_FORMAT) as archive:
            for name, mode in (("first.txt", 0o666), ("second.txt", 0o644)):
                entry = tarfile.TarInfo(name)
                entry.mode = mode
                archive.addfile(entry)
        if corrupt:
            data = bytearray(path.read_bytes())
            data[512] ^= 1  # Invalidate the second header checksum.
            path.write_bytes(data)
        return path.name

    def test_changed_archive_cannot_pass(self):
        name = self.make_zip([("safe", 0o644)])
        def change(stream, size, relative_file, rules):
            with (self.root / name).open("ab") as writer:
                writer.write(b"changed")
            return True

        with patch.dict(main.__globals__, _scan_format=lambda _: ("zip", change)):
            code, stdout, stderr = self.scan(name, "--json")
        self.assertEqual(code, 253)
        self.assertEqual(stderr.strip(), "INVALID_INPUT")
        self.assertFalse(json.loads(stdout)["complete"])

    def test_output_encoding_contract(self):
        reference = SCRIPT.parents[1] / "references/input-format.md"
        text = reference.read_text(encoding="utf-8")
        self.assertIn("redirected stdout to UTF-8", text)
        self.assertIn("Interactive terminals", text)
        self.assertIn("explicit argument list", text)
        for tty, explicit in ((False, False), (True, False), (False, True)):
            args = ["explain", "R004"]
            with patch("sys.argv", ["archiveproof"] + args), patch("sys.stdout") as output:
                output.isatty.return_value = tty
                self.assertEqual(main(args if explicit else None), 0)
                if tty or explicit:
                    output.reconfigure.assert_not_called()
                else:
                    output.reconfigure.assert_called_once_with(encoding="utf-8")

    def test_help(self):
        for args, expected in ((("--help",), "explain"), (("scan", "--help"), "--root")):
            with self.subTest(args=args):
                stdout, stderr = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as raised:
                        main(list(args))
                self.assertEqual(raised.exception.code, 0)
                self.assertIn(expected, stdout.getvalue())
                self.assertEqual(stderr.getvalue(), "")

    def test_explain_uses_fixed_catalog(self):
        for rule, (severity, code, detail) in RUNTIME["RULES"].items():
            with self.subTest(rule=rule):
                self.assertEqual(
                    self.invoke("explain", rule),
                    (0, f"{rule} ({severity}, exit={code}) {detail}\n", ""),
                )
        self.assertEqual(self.invoke("explain", "synthetic-invalid"), (254, "", USAGE_TEXT))

    def test_json_empty_zip(self):
        code, out, err = self.scan(self.make_zip([]), "--json")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out), {
            "schema_version": "1", "format": "zip", "status": "pass",
            "complete": True, "findings": [], "error": None, "exit_code": 0,
        })

    def test_wheel_routes_to_zip_reader(self):
        filename = self.make_zip([("sample.txt", 0o644)], "sample.WHL")
        code, out, err = self.scan(filename, "--json")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out)["format"], "wheel")

    def test_tar_routes_to_tar_reader(self):
        code, out, err = self.scan(self.make_tar(), "--json")
        report = json.loads(out)
        self.assertEqual((code, err, report["format"]), (4, "", "tar"))
        self.assertTrue(report["complete"])
        self.assertEqual([finding["rule_id"] for finding in report["findings"]], ["R004"])

    def test_lowest_observed_rule_wins_and_output_is_deterministic(self):
        filename = self.make_zip([
            ("synthetic-\u00e9.txt", 0o666), ("../outside.txt", 0o666),
        ], "synthetic-archive.zip")
        result = self.scan(filename, "--json")
        self.assertEqual(result, self.scan(filename, "--json"))
        code, out, err = result
        self.assertEqual((code, err), (1, ""))
        report = json.loads(out)
        self.assertEqual((report["status"], report["complete"]), ("blocked", True))
        self.assertEqual(
            [(f["rule_id"], f["entry_index"]) for f in report["findings"]],
            [("R001", 1), ("R004", 0), ("R004", 1)],
        )
        for option in ((), ("--json",), ("--ndjson",)):
            _, rendered, _ = self.scan(filename, *option)
            rendered.encode("ascii")  # Fixed report text also encodes as UTF-8.
            for private_text in ("synthetic-", "outside.txt", str(self.root)):
                self.assertNotIn(private_text, rendered)

    def assert_block(self, filename, rule, code, *options):
        result, out, err = self.scan(filename, "--json", *options)
        self.assertEqual((result, err), (code, ""))
        report = json.loads(out)
        self.assertEqual((report["status"], report["exit_code"]), ("blocked", code))
        self.assertIn((rule, code, False), [
            (f["rule_id"], f["exit_code"], f["suppressed"]) for f in report["findings"]
        ])

    def test_traversal_blocks(self):
        self.assert_block(self.make_zip([("../../outside.txt", 0o644)]), "R001", 1)

    def test_absolute_path_blocks(self):
        self.assert_block(self.make_zip([("/etc/outside.txt", 0o644)]), "R001", 1)

    def test_duplicate_blocks(self):
        with self.assertWarnsRegex(UserWarning, "Duplicate name"):
            name = self.make_zip([("a.txt", 0o644), ("a.txt", 0o644)])
        self.assert_block(name, "R002", 2)

    def test_symlink_blocks(self):
        entry = zipfile.ZipInfo("link")
        entry.create_system = 3
        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
        with zipfile.ZipFile(self.root / "link.zip", "w") as archive:
            archive.writestr(entry, b"/etc/passwd")
        self.assert_block("link.zip", "R003", 3)

    def test_hardlink_blocks(self):
        with tarfile.open(self.root / "hardlink.tgz", "w:gz") as archive:
            entry = tarfile.TarInfo("h")
            entry.type = tarfile.LNKTYPE
            entry.linkname = "../../outside"
            archive.addfile(entry)
        self.assert_block("hardlink.tgz", "R003", 3)

    def test_setuid_blocks(self):
        self.assert_block(self.make_zip([("tool", 0o4755)]), "R004", 4)

    def test_high_ratio_zip_blocks(self):
        with zipfile.ZipFile(self.root / "ratio.zip", "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("zeros.bin", bytes(5_000_000))
        self.assert_block("ratio.zip", "R005", 5)

    def test_xz_tar_blocks(self):
        with tarfile.open(self.root / "sample.tar.xz", "w:xz") as archive:
            archive.addfile(tarfile.TarInfo("sample"))
        self.assert_block("sample.tar.xz", "R007", 7)

    def test_executable_wheel_passes_by_default(self):
        name = self.make_zip([("bin/tool", 0o755)], "package.whl")
        self.assertEqual(self.scan(name, "--quiet"), (0, "", ""))

    def test_deny_exec_and_waiver(self):
        name = self.make_zip([("bin/tool", 0o755)])
        self.assert_block(name, "R004", 4, "--deny-exec")
        code, out, err = self.scan(name, "--json", "--deny-exec", "--allow-rule", "R004")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual([(f["rule_id"], f["suppressed"]) for f in json.loads(out)["findings"]],
                         [("R004", True)])

    def test_padded_six_byte_tar_gz_passes(self):
        with tarfile.open(self.root / "tiny.tar.gz", "w:gz", format=tarfile.USTAR_FORMAT) as archive:
            entry = tarfile.TarInfo("app/readme.txt")
            entry.size = 6
            archive.addfile(entry, io.BytesIO(b"hello\n"))
        self.assertEqual(self.scan("tiny.tar.gz", "--quiet"), (0, "", ""))
        self.assertEqual(self.scan("tiny.tar.gz", "--quiet", "--max-ratio", "1"), (0, "", ""))
        self.assert_block("tiny.tar.gz", "R005", 5, "--max-size", "4096")

    def test_permission_suppression_remains_visible_and_passes(self):
        filename = self.make_zip([("sample.txt", 0o666)])
        code, out, err = self.scan(filename, "--json", "--allow-rule", "R004")
        report = json.loads(out)
        self.assertEqual((code, err, report["status"], report["complete"]), (0, "", "pass", True))
        self.assertEqual(len(report["findings"]), 1)
        self.assertTrue(report["findings"][0]["suppressed"])
        code, out, err = self.scan(filename, "--allow-rule", "R004")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("policy passed (complete=true, exit=0)", out)
        self.assertIn("R004 (medium, entry 0, suppressed)", out)

    def test_count_stop_preserves_lowest_observed_rule(self):
        filename = self.make_zip([
            ("first", 0o666), ("second", 0o644), ("../unobserved", 0o644),
        ])
        for options, expected in (((), 4), (("--allow-rule", "R004"), 6)):
            with self.subTest(options=options):
                code, out, err = self.scan(filename, "--json", "--max-count", "1", *options)
                report = json.loads(out)
                self.assertEqual((code, err, report["status"]), (expected, "", "blocked"))
                self.assertFalse(report["complete"])
                self.assertEqual([f["rule_id"] for f in report["findings"]], ["R004", "R006"])

    def test_archive_size_early_stop_has_null_entry_index(self):
        code, out, err = self.scan(self.make_zip([]), "--json", "--max-size", "1")
        self.assertEqual((code, err), (5, ""))
        report = json.loads(out)
        self.assertFalse(report["complete"])
        self.assertIsNone(report["findings"][0]["entry_index"])

    def test_ndjson_always_ends_with_equivalent_summary(self):
        cases = (
            (self.make_zip([], "empty.zip"), (), 0),
            (self.make_zip([("one", 0o666), ("two", 0o644)]), ("--max-count", "1"), 4),
            (self.make_tar(corrupt=True), (), 253),
        )
        for filename, options, expected in cases:
            with self.subTest(filename=filename):
                code, out, err = self.scan(filename, "--ndjson", *options)
                json_code, json_out, json_err = self.scan(filename, "--json", *options)
                self.assertEqual((code, err), (json_code, json_err))
                self.assertEqual(code, expected)
                records = [json.loads(line) for line in out.splitlines()]
                report = json.loads(json_out)
                findings = report.pop("findings")
                self.assertEqual(records, [
                    *({"type": "finding", **finding} for finding in findings),
                    {"type": "summary", **report},
                ])

    def test_input_error_overrides_findings(self):
        code, out, err = self.scan(self.make_tar(corrupt=True), "--json")
        report = json.loads(out)
        self.assertEqual((code, err, report["error"]), (253, "INVALID_INPUT\n", "INVALID_INPUT"))
        self.assertEqual(report["status"], "error")
        self.assertFalse(report["complete"])
        self.assertEqual([f["rule_id"] for f in report["findings"]], ["R004"])

    def test_quiet_preserves_exit_and_stderr(self):
        self.assertEqual(self.scan(self.make_zip([("sample", 0o666)]), "--quiet"), (4, "", ""))
        self.assertEqual(self.scan("../outside.zip", "--quiet"), (253, "", "INVALID_INPUT\n"))

    def test_parser_and_internal_errors_are_bounded(self):
        filename = self.make_zip([("sample", 0o666)])
        for error, code, diagnostic in (
            (RUNTIME["ParserBudget"](), 253, "PARSER_BUDGET"),
            (RuntimeError("synthetic-private"), 255, "INTERNAL_ERROR"),
        ):
            with self.subTest(diagnostic=diagnostic):
                def fail_after_finding(stream, size, relative_file, rules):
                    rules.disallowed_compression()
                    raise error

                with patch.dict(main.__globals__, {"scan_zip": fail_after_finding}):
                    observed, out, err = self.scan(filename, "--json")
                report = json.loads(out)
                self.assertEqual((observed, err), (code, diagnostic + "\n"))
                self.assertEqual((report["error"], report["complete"]), (diagnostic, False))
                self.assertEqual([f["rule_id"] for f in report["findings"]], ["R007"])
                self.assertNotIn("synthetic-private", out)

    def test_recognized_excluded_tar_compression_is_incomplete(self):
        filename = "sample.tar.bz2"
        (self.root / filename).write_bytes(b"BZh")
        code, out, err = self.scan(filename, "--json")
        report = json.loads(out)
        self.assertEqual((code, err, report["format"]), (7, "", "tar"))
        self.assertFalse(report["complete"])
        self.assertEqual([f["rule_id"] for f in report["findings"]], ["R007"])

    def test_ratio_limit_uses_exact_decimal(self):
        filename = self.make_zip([("sample", 0o644)], payload=bytes(1_048_577))
        self.assertEqual(self.scan(filename, "--quiet", "--max-ratio", "100"), (0, "", ""))
        self.assertEqual(self.scan(filename, "--quiet", "--max-ratio", "1.0"), (0, "", ""))
        self.assertEqual(self.scan(filename, "--quiet", "--max-ratio", ".999"), (5, "", ""))

    def test_ratio_with_large_denominator_reaches_scan(self):
        ratio = "." + "0" * 4299 + "1"
        self.assertEqual(self.scan(self.make_zip([]), "--quiet", "--max-ratio", ratio), (0, "", ""))
        self.assertEqual(
            self.scan(self.make_zip([("sample", 0o644)], payload=bytes(1_048_577)),
                      "--quiet", "--max-ratio", ratio),
            (5, "", ""),
        )

    def test_invalid_usage_has_fixed_diagnostic(self):
        for options in (
            ("--json", "--ndjson"), ("--js",), ("--allow-rule", "R001"),
            ("--max-size", "0"), ("--max-size", "2147483649"),
            ("--max-count", "1.5"), ("--max-count", "1000001"),
            ("--max-ratio", "NaN"), ("--max-ratio", "inf"),
            ("--max-ratio", "0"), ("--max-ratio", "100.01"),
        ):
            with self.subTest(options=options):
                self.assertEqual(self.scan("synthetic.zip", *options), (254, "", usage_text(options)))
        self.assertEqual(self.invoke("scan"), (254, "", USAGE_TEXT))
        for mode in ("--json", "--ndjson", "--quiet"):
            self.assertEqual(self.invoke("scan", mode), (254, "", "INVALID_USAGE\n"))

    def test_scan_without_root_uses_the_archive_folder(self):
        name = self.make_zip([("sample", 0o644)])
        path = self.root / name
        self.assertEqual(self.invoke("scan", str(path)), (0, "policy passed (complete=true, exit=0)\n", ""))
        blocked = self.root / self.make_zip([("other", 0o666)])
        with_root = self.scan(blocked.name, "--json")
        self.assertEqual(self.invoke("scan", "--json", str(blocked)), with_root)
        before = os.getcwd()
        try:
            os.chdir(self.root)
            self.assertEqual(self.invoke("scan", "--json", blocked.name), with_root)
        finally:
            os.chdir(before)

    def test_scan_without_root_keeps_input_checks(self):
        missing = str(self.root / "private-name.zip")
        code, out, err = self.invoke("scan", missing)
        self.assertEqual((code, err), (253, INPUT_TEXT))
        self.assertNotIn("private-name", out + err)
        for path in ("", str(self.root), str(self.root) + "/", str(self.root / ".." / "x.zip")):
            with self.subTest(path=path):
                self.assertEqual(self.invoke("scan", path)[0], 253)
                self.assertEqual(self.invoke("scan", "--quiet", path), (253, "", "INVALID_INPUT\n"))
        name = self.make_zip([("sample", 0o644)])
        folder, link = self.root / "folder", self.root / "link"
        folder.mkdir()
        (folder / name).write_bytes((self.root / name).read_bytes())
        try:
            link.symlink_to(folder, target_is_directory=True)
        except OSError:
            self.skipTest("symbolic links are not available")
        self.assertEqual(self.invoke("scan", str(folder / name))[0], 0)
        self.assertEqual(self.invoke("scan", str(link / name))[0], 253)

    def test_show_names_escapes_untrusted_names(self):
        for raw, shown in (
            ("../../etc/x", '"../../etc/x"'),
            ("\x1b[31mred", '"\\x1b[31mred"'),
            ("a\nPASS", '"a\\nPASS"'),
            ("\u202egnp.exe", '"\\u202egnp.exe"'),
            ("\u0645\u0644\u0641", '"\\u0645\\u0644\\u0641"'),
            ('say "hi"', '"say \\"hi\\""'),
            ("a" * 150 + "b" * 150, '"' + "a" * 100 + '" ... "' + "b" * 100 + '"'),
        ):
            with self.subTest(raw=raw):
                result = RUNTIME["_safe_name"](raw)
                self.assertEqual(result, shown)
                self.assertTrue(result.isascii() and result.isprintable())

    def test_show_names_is_text_only_and_off_by_default(self):
        name = self.make_zip([("fine", 0o644), ("private-name", 0o666)])
        code, plain, err = self.scan(name)
        self.assertNotIn("private-name", plain)
        named = self.scan(name, "--show-names")
        self.assertEqual(named, (code, plain + '  name: "private-name"\n', err))
        for mode in ("--json", "--ndjson", "--quiet"):
            self.assertEqual(self.scan(name, "--show-names", mode), (254, "", "INVALID_USAGE\n"))

    def test_version(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), self.assertRaises(SystemExit) as raised:
            main(["--version"])
        self.assertEqual((raised.exception.code, stdout.getvalue()), (0, f"archiveproof {RUNTIME['VERSION']}\n"))

    def test_demo_defaults_to_flagged(self):
        expected = (
            4,
            "policy blocked (complete=true, exit=4)\n"
            "R004 (medium, entry 0) Member has disallowed permission bits.\n",
            "",
        )
        self.assertEqual(self.invoke("demo"), expected)
        self.assertEqual(self.invoke("demo", "--stage", "flagged"), expected)

    def test_demo_baseline_json_and_ndjson(self):
        expected = {
            "schema_version": "1", "format": "zip", "status": "pass",
            "complete": True, "findings": [], "error": None, "exit_code": 0,
        }
        code, out, err = self.invoke("demo", "--stage", "baseline", "--json")
        self.assertEqual((code, err, json.loads(out)), (0, "", expected))
        code, out, err = self.invoke("demo", "--stage", "baseline", "--ndjson")
        del expected["findings"]
        self.assertEqual((code, err, json.loads(out)), (0, "", {"type": "summary", **expected}))

    def test_demo_quiet_and_invalid_options(self):
        self.assertEqual(self.invoke("demo", "--quiet"), (4, "", ""))
        self.assertEqual(self.invoke("demo", "--stage", "baseline", "--quiet"), (0, "", ""))
        for options in (
            ("--stage", "../outside"),
            ("--root", str(self.root)),
            ("--allow-rule", "R004"),
            ("--json", "--quiet"),
        ):
            with self.subTest(options=options):
                self.assertEqual(self.invoke("demo", *options), (254, "", usage_text(options)))

    def test_demo_fixture_metadata_and_payload(self):
        fixtures = SCRIPT.parents[1] / "assets" / "demo"
        for stage, mode in (("flagged", 0o666), ("baseline", 0o644)):
            with self.subTest(stage=stage), zipfile.ZipFile(fixtures / f"sample-{stage}.zip") as archive:
                self.assertEqual(archive.namelist(), ["sample.txt"])
                entry = archive.getinfo("sample.txt")
                self.assertEqual(entry.create_system, 3)
                self.assertEqual(entry.external_attr >> 16, stat.S_IFREG | mode)
                self.assertEqual(entry.compress_type, zipfile.ZIP_STORED)
                self.assertEqual(entry.date_time, (1980, 1, 1, 0, 0, 0))
                self.assertEqual(archive.read(entry), b"The paper moon is made of cardboard.\n")
