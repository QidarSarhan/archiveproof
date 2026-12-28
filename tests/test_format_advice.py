"""Advice for archives whose format ArchiveProof does not read, and the scanner's own limits."""
import ast, contextlib, io, json, runpy, tempfile, unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/archiveproof/scripts/archiveproof.py"
RUNTIME = runpy.run_path(str(SCRIPT))


class FormatAdviceTests(unittest.TestCase):
    def scan(self, name, *options, content=b"x"):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder).resolve() / name
            path.write_bytes(content)
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = RUNTIME["main"](["scan", *options, str(path)])
        return code, out.getvalue(), err.getvalue()

    def test_unsupported_suffix_is_named_as_the_reason(self):
        for name in ("a.7z", "a.rar", "a.gz", "noextension", "A.ZIPX"):
            with self.subTest(name):
                code, _, err = self.scan(name)
                self.assertEqual(code, 253)
                self.assertEqual(err, f"INVALID_INPUT\n{RUNTIME['FORMAT_HINT']}\n")
                self.assertNotIn(name, err)
        self.assertIn("not supported", RUNTIME["FORMAT_HINT"])
        self.assertIn(".whl", RUNTIME["FORMAT_HINT"])

    def test_supported_suffix_keeps_the_general_advice(self):
        for name in ("a.zip", "a.WHL", "a.tar", "a.tgz", "a.tar.gz", "a.tar.xz"):
            with self.subTest(name):
                code, _, err = self.scan(name)
                self.assertEqual((code, err), (253, f"INVALID_INPUT\n{RUNTIME['INPUT_HINT']}\n"))

    def test_machine_output_is_unchanged(self):
        for option in ("--json", "--ndjson", "--quiet"):
            with self.subTest(option):
                code, out, err = self.scan("a.7z", option)
                self.assertEqual((code, err), (253, "INVALID_INPUT\n"))
        self.assertEqual(json.loads(self.scan("a.7z", "--json")[1])["error"], "INVALID_INPUT")

    def test_scanner_imports_nothing_that_can_connect_or_start_programs(self):
        names = set()
        for node in ast.walk(ast.parse(SCRIPT.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                names.add((node.module or "").split(".")[0])
        # ctypes is used on Windows only, to read file attributes.
        self.assertEqual(names, {"argparse", "ctypes", "json", "os", "re", "stat", "struct",
                                 "sys", "unicodedata", "zlib", "fractions", "pathlib", "typing"})


if __name__ == "__main__":
    unittest.main()
