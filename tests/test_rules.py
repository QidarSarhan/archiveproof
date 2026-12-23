"""Isolated structural rule tests using synthetic member records."""

import runpy
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "skills/archiveproof/scripts/archiveproof.py"
RUNTIME = runpy.run_path(str(SCRIPT))
normalize = RUNTIME["normalize_member_name"]
Member = RUNTIME["Member"]
RuleEvaluator = RUNTIME["RuleEvaluator"]
InvalidInput = RUNTIME["InvalidInput"]
ParserBudget = RUNTIME["ParserBudget"]


def add(rules, name, kind="file", **metadata):
    return rules.add_member(Member(normalize(name), kind, **metadata))


def observed(rules):
    return [(finding["rule_id"], finding["entry_index"]) for finding in rules.findings()]


class VirtualPathTests(unittest.TestCase):
    def test_rooted_drive_and_escaping_paths(self):
        for name in (
            "/file", r"\file", r"\\host\share\file", r"\\?\C:\file",
            "C:file", r"D:\file", "./C:file", "../file", r"a\..\..\file",
        ):
            with self.subTest(name=name):
                self.assertIsNone(normalize(name))
        rules = RuleEvaluator()
        add(rules, "../file")
        self.assertEqual(observed(rules), [("R001", 0)])

    def test_lexical_normalization(self):
        self.assertEqual(normalize(r"Root\.\sub/..//FILE"), ("root", "file"))

    def test_repeated_components_after_parent_segments(self):
        self.assertEqual(normalize("Stra\u00dfe/Stra\u00dfe/../../Stra\u00dfe/FILE/Stra\u00dfe"),
                         ("strasse", "file", "strasse"))

    def test_ambiguous_names_are_input_errors(self):
        for name in (
            "", "file\0other", "file\nother", "file.", "file ", " file", "a/.. /file",
            "a/data:stream", "x/NUL.txt", "x/COM\u00b9", "AUX/../file", "\ud800",
        ):
            with self.subTest(name=repr(name)):
                with self.assertRaisesRegex(InvalidInput, "^INVALID_INPUT$"):
                    normalize(name)

    def test_root_directory_is_allowed_but_root_file_is_invalid(self):
        rules = RuleEvaluator()
        add(rules, ".", "directory")
        with self.assertRaises(InvalidInput):
            add(rules, ".")
        self.assertEqual(observed(rules), [])

    def test_decoded_and_canonical_byte_limits(self):
        limit = RUNTIME["MAX_CANONICAL_NAME_BYTES"]
        self.assertEqual(normalize("x" * (limit - 1)), ("x" * (limit - 1),))
        self.assertEqual(normalize("\u00e9" * (limit // 2)), ("\u00e9" * (limit // 2),))
        for name in ("x" * (limit + 1), "\u00e9" * (limit // 2 + 1), "\u0130" * 1500):
            with self.subTest(length=len(name)):
                with self.assertRaisesRegex(ParserBudget, "^PARSER_BUDGET$"):
                    normalize(name)

    def test_exact_lexical_unicode_and_casefold_duplicates(self):
        for first, second in (
            ("sample", "sample"),
            (r"A\sample", "a//b/../sample"),
            ("caf\u00e9", "cafe\u0301"),
            ("Stra\u00dfe", "STRASSE"),
        ):
            with self.subTest(first=first, second=second):
                rules = RuleEvaluator()
                add(rules, first)
                add(rules, second)
                self.assertEqual(observed(rules), [("R002", 1)])

    def test_file_prefix_conflicts_in_both_orders(self):
        for names in (("tree", "TREE/a/b"), ("TREE/a/b", "tree")):
            with self.subTest(names=names):
                rules = RuleEvaluator()
                for name in names:
                    add(rules, name)
                self.assertEqual(observed(rules), [("R002", 1)])

    def test_explicit_and_implicit_directories_coexist(self):
        rules = RuleEvaluator()
        add(rules, "tree/a")
        add(rules, "TREE/", "directory")
        add(rules, "tree/b")
        self.assertEqual(observed(rules), [])
        add(rules, "tree", "directory")
        self.assertEqual(observed(rules), [("R002", 3)])

    def test_duplicate_directory_cannot_clear_file_prefix(self):
        rules = RuleEvaluator()
        add(rules, "tree")
        add(rules, "tree", "directory")
        add(rules, "tree/a")
        self.assertEqual(observed(rules), [("R002", 1), ("R002", 2)])


class RuleTests(unittest.TestCase):
    def test_links_are_findings_even_without_target_inspection(self):
        rules = RuleEvaluator()
        add(rules, "existing")
        add(rules, "sym", "symlink")
        add(rules, "hard", "hardlink")
        add(rules, "sym/child")
        self.assertEqual(observed(rules), [("R002", 3), ("R003", 1), ("R003", 2)])

    def test_permissions(self):
        for kind, mode in (
            ("directory", 0o755), ("file", 0o644), ("file", 0o1000),
            ("file", 0o100), ("file", 0o010), ("file", 0o001),
            ("file", 0o4644), ("file", 0o2644), ("file", 0o646),
            ("directory", 0o4755), ("directory", 0o2755), ("directory", 0o777),
        ):
            expected = [] if mode in (0o755, 0o644, 0o1000, 0o100, 0o010, 0o001) else [("R004", 0)]
            with self.subTest(kind=kind, mode=oct(mode)):
                rules = RuleEvaluator()
                add(rules, "sample", kind, mode=mode)
                self.assertEqual(observed(rules), expected)

    def test_deny_exec_only_checks_regular_file_execute_bits(self):
        rules = RuleEvaluator(deny_exec=True)
        add(rules, "dir", "directory", mode=0o755)
        for mode in (0o100, 0o010, 0o001):
            add(rules, str(mode), mode=mode)
        self.assertEqual(observed(rules), [("R004", 1), ("R004", 2), ("R004", 3)])

    def test_waiver_only_marks_permissions_and_keeps_fixed_details(self):
        rules = RuleEvaluator(allow_permissions=True)
        add(rules, "../synthetic", "hardlink", mode=0o666)
        findings = rules.findings()
        self.assertEqual(observed(rules), [("R001", 0), ("R003", 0), ("R004", 0)])
        self.assertEqual([item["suppressed"] for item in findings], [False, False, True])
        for finding in findings:
            severity, code, detail = RUNTIME["RULES"][finding["rule_id"]]
            self.assertEqual(finding["severity"], severity)
            self.assertEqual(finding["exit_code"], code)
            self.assertEqual(finding["detail"], detail)

    def test_input_and_tar_stream_size_boundaries(self):
        for check in ("check_input_size", "check_tar_stream"):
            for size in (7, 8, 9):
                with self.subTest(check=check, size=size):
                    rules = RuleEvaluator(max_size=8)
                    self.assertEqual(getattr(rules, check)(size), size > 8)
                    self.assertEqual(observed(rules), [("R005", None)] if size > 8 else [])

    def test_expanded_total_and_count_stop_together(self):
        rules = RuleEvaluator(max_size=8, max_count=2)
        self.assertFalse(add(rules, "one", size=7))
        self.assertFalse(add(rules, "two", size=1))
        self.assertTrue(add(rules, "three", size=1))
        self.assertEqual(observed(rules), [("R005", 2), ("R006", 2)])

    def test_zip_and_gzip_ratio_decimal_boundaries(self):
        for expanded in (2_899_999, 2_900_000, 2_900_001):
            with self.subTest(expanded=expanded):
                zip_rules = RuleEvaluator(max_ratio="2.9")
                gzip_rules = RuleEvaluator(max_ratio="2.9")
                self.assertEqual(add(zip_rules, "sample", size=expanded, compressed_size=1_000_000),
                                 expanded > 2_900_000)
                self.assertEqual(gzip_rules.check_tar_stream(expanded, compressed=1_000_000),
                                 expanded > 2_900_000)
                self.assertEqual(observed(zip_rules), [("R005", 0)] if expanded > 2_900_000 else [])
                self.assertEqual(observed(gzip_rules), [("R005", None)] if expanded > 2_900_000 else [])

    def test_ratio_starts_strictly_above_one_mib(self):
        for size in (1_048_575, 1_048_576, 1_048_577):
            with self.subTest(size=size):
                self.assertEqual(add(RuleEvaluator(), "data", size=size, compressed_size=100),
                                 size > 1_048_576)
                self.assertEqual(RuleEvaluator().check_tar_stream(size, compressed=100),
                                 size > 1_048_576)

    def test_default_ratio_and_independent_member_check(self):
        rules = RuleEvaluator()
        self.assertFalse(add(rules, "stored", size=2_000_000, compressed_size=2_000_000))
        self.assertFalse(add(rules, "at-limit", size=2_000_000, compressed_size=20_000))
        self.assertTrue(add(rules, "over-limit", size=2_000_001, compressed_size=20_000))
        self.assertEqual(observed(rules), [("R005", 2)])

    def test_zero_compressed_size(self):
        rules = RuleEvaluator()
        self.assertFalse(add(rules, "empty", compressed_size=0))
        self.assertFalse(add(rules, "small", size=1_048_576, compressed_size=0))
        self.assertTrue(add(rules, "nonempty", size=1, compressed_size=0))
        self.assertEqual(observed(rules), [("R005", 2)])

    def test_zip_aggregate_ratio(self):
        rules = RuleEvaluator(max_ratio=2)
        self.assertFalse(add(rules, "one", size=524_288, compressed_size=100))
        self.assertFalse(add(rules, "two", size=524_288, compressed_size=100))
        self.assertTrue(add(rules, "three", size=1, compressed_size=1))
        self.assertEqual(observed(rules), [("R005", 2)])

    def test_unsupported_compression_order_and_scope(self):
        rules = RuleEvaluator()
        rules.disallowed_compression(2)
        rules.disallowed_compression()
        rules.disallowed_compression(0)
        add(rules, "../sample")
        self.assertEqual(observed(rules), [("R001", 0), ("R007", None), ("R007", 0), ("R007", 2)])

    def test_finding_budget_counts_suppressed_and_retains_observed(self):
        with patch.dict(RuleEvaluator._record.__globals__, {"MAX_FINDINGS": 2}):
            rules = RuleEvaluator(allow_permissions=True)
            add(rules, "one", mode=0o666)
            add(rules, "two", mode=0o666)
            with self.assertRaisesRegex(ParserBudget, "^PARSER_BUDGET$"):
                add(rules, "three", mode=0o666)
        self.assertEqual(observed(rules), [("R004", 0), ("R004", 1)])
