"""Static contract checks for the scanner and skill metadata."""

import json
import re
import runpy
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "archiveproof"


class ContractFacts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runtime = runpy.run_path(str(SKILL / "scripts" / "archiveproof.py"))
        cls.manifest = json.loads((ROOT / "product.json").read_text(encoding="utf-8"))
        cls.schema = json.loads((SKILL / "docs" / "schema.json").read_text(encoding="utf-8"))

    def test_metadata_agrees(self):
        self.assertEqual(self.manifest["version"], self.runtime["VERSION"])
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn(f'  version: "{self.runtime["VERSION"]}"', skill.split("---")[1].splitlines())
        self.assertFalse(self.manifest["allow_implicit_invocation"])
        agent = (SKILL / "agents" / "openai.yaml").read_text(encoding="utf-8")
        active = [
            line.rstrip() for line in agent.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        self.assertEqual(active, [
            "interface:",
            f'  display_name: "{self.manifest["display_name"]}"',
            f'  short_description: "{self.manifest["short_description"]}"',
            f'  default_prompt: "{self.manifest["default_prompt"]}"',
            "policy:",
            "  allow_implicit_invocation: false",
        ])

    def test_current_scanner_scope_is_documented(self):
        security = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
        visible = re.sub(r"<!--.*?(?:-->|\Z)", "", security, flags=re.DOTALL)
        scope = re.split(r"\n[ \t]*\n", visible.strip())[-1]
        self.assertEqual(
            " ".join(scope.split()),
            "The `scan` and `demo` commands use the local input opener and route supported "
            "archives to the structural readers. CI runs the test suite on Linux, Windows and "
            "macOS. The scanner rejected [live directory junctions on NTFS]"
            "(skills/archiveproof/references/limits.md#known-limitations) at the selected "
            "root and below it. Identical behavior across filesystems remains unconfirmed.",
        )
        reference = (SKILL / "references/limits.md").read_text(encoding="utf-8")
        visible = re.sub(r"<!--.*?(?:-->|\Z)", "", reference, flags=re.DOTALL)
        self.assertEqual(visible.count("## Known limitations\n"), 1)
        limitations = visible.split("## Known limitations\n")[1]
        self.assertIn("On Windows build 10.0.26300.9974 (NTFS, Python 3.12.14), "
                      "the scanner rejected a junction as the root", limitations)
        self.assertIn("Other reparse point types and identical behavior across "
                      "filesystems remain unconfirmed.", limitations)
        limits = " ".join(self.manifest["limits"])
        self.assertIn("The CLI scans selected local archives and bundled demo fixtures.", limits)
        self.assertIn("The operating limits are fixed defaults, not measured optimums.", limits)

    def test_rule_contract_agrees(self):
        catalog = self.runtime["RULES"]
        self.assertEqual(list(catalog), [f"R{index:03}" for index in range(1, 8)])
        self.assertEqual(self.manifest["facts"]["rules"]["value"], len(catalog))
        reference = (SKILL / "references" / "rules.md").read_text(encoding="utf-8")
        for shape in ("finding", "findingRecord"):
            rules = self.schema["$defs"][shape]["oneOf"]
            self.assertEqual(len(rules), len(catalog))
            for (rule_id, (severity, code, detail)), rule in zip(catalog.items(), rules):
                with self.subTest(shape=shape, rule=rule_id):
                    expected = {
                        "rule_id": {"const": rule_id},
                        "severity": {"const": severity},
                        "exit_code": {"const": code},
                        "detail": {"const": detail},
                    }
                    if rule_id != "R004":
                        expected["suppressed"] = {"const": False}
                    self.assertEqual(rule["properties"], expected)
                    self.assertIn(f"| {rule_id} | {severity} | {code} | {detail} |", reference)

    def test_report_version_and_finding_budget_agree(self):
        properties = self.schema["$defs"]["report"]["properties"]
        self.assertEqual(properties["schema_version"]["const"], self.runtime["SCHEMA_VERSION"])
        self.assertEqual(properties["findings"]["maxItems"], self.runtime["MAX_FINDINGS"])
