"""Check the example workflows as text without a YAML dependency."""

from pathlib import Path
import re
import unittest


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class WorkflowExamples(unittest.TestCase):
    def test_read_only_checks(self):
        for name in ("python-release.yml", "npm-pack.yml"):
            with self.subTest(workflow=name):
                text = (EXAMPLES / name).read_text(encoding="utf-8")
                pins = re.findall(
                    r"(?m)^ *(?:- +)?uses: +QidarSarhan/archiveproof@(.+)$", text
                )
                self.assertTrue(pins, "missing ArchiveProof step")
                for pin in pins:
                    self.assertRegex(pin, r"^[0-9a-fA-F]{40} +# +v\d+\.\d+\.\d+ *$")

                self.assertRegex(text, r"(?m)^permissions: *\n +contents: +read *$")
                steps = "\n".join(line.partition("#")[0] for line in text.splitlines())
                self.assertNotRegex(
                    steps, r"(?i)\bpublish\b|\btwine +upload\b|\bgh +release +(create|upload)\b"
                )
