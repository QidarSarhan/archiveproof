"""TAR reader tests using synthetic in-memory archives."""

import bz2
import gzip
import io
import lzma
import runpy
import tarfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "skills/archiveproof/scripts/archiveproof.py"
RUNTIME = runpy.run_path(str(SCRIPT))
scan_tar = RUNTIME["scan_tar"]
RuleEvaluator = RUNTIME["RuleEvaluator"]
InvalidInput = RUNTIME["InvalidInput"]
ParserBudget = RUNTIME["ParserBudget"]
END = bytes(1024)


def record(name="sample.txt", payload=b"", kind=tarfile.REGTYPE, mode=0o644,
           target="", format=tarfile.USTAR_FORMAT):
    info = tarfile.TarInfo(name)
    info.type = kind
    info.mode = mode
    info.linkname = target
    info.size = len(payload)
    return info.tobuf(format) + payload + bytes(-len(payload) % 512)


def pax(key, value):
    body = b" " + key + b"=" + value + b"\n"
    length = len(body) + 1
    while len(str(length)) + len(body) != length:
        length = len(str(length)) + len(body)
    return str(length).encode("ascii") + body


def findings(rules):
    return [(item["rule_id"], item["entry_index"]) for item in rules.findings()]


def rechksum(block):
    block[148:156] = b"        "
    block[148:156] = f"{sum(block):06o}".encode("ascii") + b"\0 "
    return bytes(block)


class BoundedStream(io.BytesIO):
    def read(self, count=-1):
        if not 0 < count <= RUNTIME["TAR_READ_BYTES"]:
            raise AssertionError(f"unbounded read: {count}")
        return super().read(count)


class TarTests(unittest.TestCase):
    def scan(self, data, name="sample.tar", rules=None):
        if rules is None:
            rules = RuleEvaluator()
        return scan_tar(BoundedStream(data), len(data), name, rules), findings(rules)

    def test_path_node_budget_counts_only_new_prefixes(self):
        data = record("a/b/c", mode=0o666) + record("a/b/d")
        rules = RuleEvaluator()
        with patch.dict(RuleEvaluator._track_path.__globals__, {"MAX_PATH_NODES": 4}):
            self.assertEqual(self.scan(data + END), (True, [("R004", 0)]))
            with self.assertRaisesRegex(ParserBudget, "^PARSER_BUDGET$"):
                self.scan(data + record("a/b/e") + END, rules=rules)
        self.assertEqual(findings(rules), [("R004", 0)])

    def test_ustar_and_v7(self):
        entry = record(payload=b"synthetic", mode=0o644)
        v7 = bytearray(entry[:512])
        v7[257:] = bytes(255)
        v7[156] = 0
        for data in (entry, rechksum(v7) + entry[512:]):
            self.assertEqual(self.scan(data + END), (True, []))

    def test_gzip_and_suffix_alias(self):
        payload = bytes(range(256))
        data = gzip.compress(record(payload=payload) + END, mtime=0)
        for name in ("sample.tar.gz", "sample.TGZ"):
            with self.subTest(name=name):
                self.assertEqual(self.scan(data, name), (True, []))

    def test_empty_tar_and_extra_zero_blocks(self):
        self.assertEqual(self.scan(END), (True, []))
        self.assertEqual(self.scan(END + bytes(1024)), (True, []))

    def test_suffix_and_compression_mismatch(self):
        for data, name in ((END, "sample.zip"), (END, "sample.tar.gz"),
                           (gzip.compress(END), "sample.tar"), (END, "sample.txz")):
            with self.subTest(name=name), self.assertRaises(InvalidInput):
                self.scan(data, name)

    def test_excluded_compression(self):
        for data, name in ((bz2.compress(END), "sample.TBZ2"),
                           (lzma.compress(END), "sample.tar.xz")):
            with self.subTest(name=name):
                self.assertEqual(self.scan(data, name), (False, [("R007", None)]))

    def test_truncated_headers_payloads_and_trailer(self):
        entry = record(payload=b"sample")
        for data in (b"", entry[:511], entry[:515], entry[:1023], entry,
                     entry + END[:512], END + b"\0"):
            with self.subTest(size=len(data)), self.assertRaises(InvalidInput):
                self.scan(data)

    def test_checksum_and_binary_size_rejected(self):
        broken = bytearray(record())
        broken[0] ^= 1
        binary = bytearray(record())
        binary[124] = 128
        for entry in (bytes(broken), rechksum(binary)):
            with self.assertRaises(InvalidInput):
                self.scan(entry + END)

    def test_invalid_padding_and_trailing_archive(self):
        entry = bytearray(record(payload=b"x"))
        entry[-1] = 1
        for data in (bytes(entry) + END, END + record() + END):
            with self.assertRaises(InvalidInput):
                self.scan(data)

    def test_gzip_integrity_and_single_member(self):
        good = gzip.compress(record(payload=bytes(range(256))) + END, mtime=0)
        damaged = bytearray(good)
        damaged[-8] ^= 1
        for data in (good[:-1], bytes(damaged), good + b"\0", good + good):
            with self.assertRaises(InvalidInput):
                self.scan(data, "sample.tgz")

    def test_paths_modes_directories_and_links(self):
        data = (record("../escape") + record("folder", kind=tarfile.DIRTYPE, mode=0o755)
                + record("folder/file", mode=0o666)
                + record("symlink", kind=tarfile.SYMTYPE, target="../outside")
                + record("hardlink", kind=tarfile.LNKTYPE, target="folder/file") + END)
        self.assertEqual(self.scan(data), (True, [
            ("R001", 0), ("R003", 3), ("R003", 4), ("R004", 2),
        ]))

    def test_sparse_special_and_global_extensions_are_errors(self):
        for kind in (tarfile.GNUTYPE_SPARSE, tarfile.FIFOTYPE, tarfile.CHRTYPE,
                     tarfile.BLKTYPE, tarfile.XGLTYPE, b"Z"):
            with self.subTest(kind=kind), self.assertRaises(InvalidInput):
                self.scan(record(kind=kind) + END)

    def test_ustar_prefix_and_pax_path_and_linkpath(self):
        prefix = "p" * 120
        long_name = prefix + "/sample.txt"
        local = record("pax", pax(b"path", long_name.encode()), tarfile.XHDTYPE)
        link = record("pax", pax(b"linkpath", b"../outside"), tarfile.XHDTYPE)
        data = (record(long_name) + local + record("placeholder") + link
                + record("link", kind=tarfile.SYMTYPE, target="placeholder") + END)
        self.assertEqual(self.scan(data), (True, [("R002", 1), ("R003", 2)]))

    def test_gnu_long_name_and_long_link(self):
        entry = record("../" + "x" * 120, kind=tarfile.SYMTYPE,
                       target="t" * 150, format=tarfile.GNU_FORMAT)
        self.assertEqual(self.scan(entry + END), (True, [("R001", 0), ("R003", 0)]))

    def test_gnu_header_rejects_a_hidden_name_prefix(self):
        for hidden in (b"../..", b"/abs", b"a/../../e", b"folder", b"14600000000"):
            with self.subTest(hidden=hidden):
                block = bytearray(record("escape.txt", format=tarfile.GNU_FORMAT))
                block[345:345 + len(hidden)] = hidden
                data = rechksum(block) + END
                with tarfile.open(fileobj=io.BytesIO(data)) as archive:
                    self.assertEqual(archive.getnames()[0], hidden.decode() + "/escape.txt")
                with self.assertRaises(InvalidInput):
                    self.scan(data)

    def test_sdist_fractional_mtime(self):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w:gz", format=tarfile.PAX_FORMAT) as archive:
            info = tarfile.TarInfo("pkg/setup.py")
            info.mtime = 1700000000.25
            archive.addfile(info)
        self.assertEqual(self.scan(stream.getvalue(), "pkg.tar.gz"), (True, []))

    def test_pax_path_accepts_a_name_cut_after_a_slash(self):
        long_name = "d" * 99 + "/sample.txt"
        local = record("pax", pax(b"path", long_name.encode()), tarfile.XHDTYPE)

        def entry(raw):
            block = bytearray(record())
            block[:100] = raw.ljust(100, b"\0")
            return rechksum(block)

        self.assertEqual(self.scan(local + entry(b"d" * 99 + b"/") + END), (True, []))
        for raw in (b"short/", b"x" * 99 + b"/"):
            with self.subTest(raw=raw[:6]), self.assertRaises(InvalidInput):
                self.scan(local + entry(raw) + END)
        with self.assertRaises(InvalidInput):
            self.scan(entry(b"d" * 99 + b"/") + END)
        split = bytearray(record())
        split[:100] = (b"d" * 48 + b"/").ljust(100, b"\0")
        split[345:500] = (b"d" * 50).ljust(155, b"\0")
        name = "d" * 50 + "/" + "d" * 48 + "/sample.txt"
        local = record("pax", pax(b"path", name.encode()), tarfile.XHDTYPE)
        with self.assertRaises(InvalidInput):
            self.scan(local + rechksum(split) + END)

    def test_pax_metadata_is_ignored_without_masking_paths(self):
        fields = ((b"mtime", b"0"), (b"atime", b"-1.25"), (b"ctime", b"1.5"),
                  (b"uname", b"user"), (b"gname", b"group"), (b"uid", b"123"),
                  (b"gid", b"456"), (b"comment", b"hello=world"))
        metadata = b"".join(pax(k, v) for k, v in fields)
        local = record("pax", metadata, tarfile.XHDTYPE)
        self.assertEqual(self.scan(local + record() + END), (True, []))
        override = record("pax", metadata + pax(b"path", b"../escape"), tarfile.XHDTYPE)
        self.assertEqual(self.scan(override + record() + END), (True, [("R001", 0)]))

    def test_pax_metadata_keeps_validation_and_budgets(self):
        for payload in (pax(b"GNU.sparse.map", b"0,1"), pax(b"other", b"x"),
                        pax(b"mtime", b"nan"), pax(b"uid", b"1.5"),
                        pax(b"comment", b"\xff"), pax(b"uname", b"a\0b"),
                        pax(b"gid", b"1") * 2, b"999 mtime=1\n"):
            with self.subTest(payload=payload), self.assertRaises(InvalidInput):
                self.scan(record("pax", payload, tarfile.XHDTYPE) + record() + END)
        with self.assertRaises(ParserBudget):
            self.scan(record("pax", pax(b"comment", b"x" * 4097), tarfile.XHDTYPE) + record() + END)

    def test_invalid_pax_overrides_and_dangling_extensions(self):
        for payload in (b"", b"999 path=x\n", pax(b"size", b"1"),
                        pax(b"path", b"x") + pax(b"path", b"y"),
                        pax(b"path", b"\xff"), pax(b"path", b"x\0y")):
            with self.subTest(payload=payload), self.assertRaises(InvalidInput):
                self.scan(record("pax", payload, tarfile.XHDTYPE) + record() + END)
        local = record("pax", pax(b"path", b"x"), tarfile.XHDTYPE)
        for data in (local + END, local + local + record() + END):
            with self.assertRaises(InvalidInput):
                self.scan(data)

    def test_fixed_budgets_before_extension_parsing(self):
        entry = record("pax", pax(b"path", b"x"), tarfile.XHDTYPE)
        for budget, limit in (("MAX_TAR_EXTENSION_BYTES", 1), ("MAX_METADATA_BYTES", 512),
                              ("MAX_RAW_NAME_BYTES", 0), ("MAX_STRUCTURAL_RECORDS", 1)):
            with self.subTest(budget=budget), self.assertRaises(ParserBudget):
                with patch.dict(scan_tar.__globals__, {budget: limit}):
                    self.scan(entry + record() + END)

    def test_count_stop_preserves_findings_without_reading_later_headers(self):
        data = record("../escape") + record("next") + b"incomplete"
        self.assertEqual(self.scan(data, rules=RuleEvaluator(max_count=1)),
                         (False, [("R001", 0), ("R006", 1)]))

    def test_input_size_and_gzip_ratio_boundaries(self):
        from fractions import Fraction

        self.assertEqual(self.scan(END, rules=RuleEvaluator(max_size=len(END))),
                         (True, []))
        self.assertEqual(self.scan(END, rules=RuleEvaluator(max_size=len(END) - 1)),
                         (False, [("R005", None)]))
        expanded = record(payload=bytes(range(256)) * 4096) + END
        data = gzip.compress(expanded, mtime=0)
        for size, ratio, expected in (
            (len(expanded), Fraction(len(expanded), len(data)), (True, [])),
            (len(expanded) - 1, 10, (False, [("R005", None)])),
            (len(expanded), Fraction(len(expanded) - 1, len(data)), (False, [("R005", None)])),
        ):
            with self.subTest(size=size, ratio=ratio):
                self.assertEqual(self.scan(data, "sample.tgz", RuleEvaluator(
                    max_size=size, max_ratio=ratio)), expected)

    def test_payload_reads_are_bounded_and_error_preserves_findings(self):
        large = record(payload=b"x" * (RUNTIME["TAR_READ_BYTES"] * 2 + 1))
        self.assertEqual(self.scan(large + END), (True, []))
        rules = RuleEvaluator()
        with self.assertRaises(InvalidInput):
            self.scan(record("../escape") + large[:513], rules=rules)
        self.assertEqual(findings(rules), [("R001", 0)])


if __name__ == "__main__":
    unittest.main()
