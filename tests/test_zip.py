"""ZIP reader tests using synthetic in-memory archives."""

import io
import runpy
import stat
import struct
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "skills/archiveproof/scripts/archiveproof.py"
RUNTIME = runpy.run_path(str(SCRIPT))
scan_zip = RUNTIME["scan_zip"]
RuleEvaluator = RUNTIME["RuleEvaluator"]
InvalidInput = RUNTIME["InvalidInput"]
ParserBudget = RUNTIME["ParserBudget"]


def fixture(*names, flags=0, method=0, extra=b"", comment=b"", signed=False):
    local = bytearray()
    directory = bytearray()
    payload = b"sample"
    sizes = (zlib.crc32(payload), len(payload), len(payload))
    for name in names:
        offset = len(local)
        local_sizes = (0, 0, 0) if flags & 8 else sizes
        local += struct.pack(
            "<4s5H3I2H", b"PK\x03\x04", 20, flags, method, 0, 0,
            *local_sizes, len(name), len(extra),
        )
        local += name + extra + payload
        if flags & 8:
            if signed:
                local += b"PK\x07\x08"
            local += struct.pack("<3I", *sizes)
        directory += struct.pack(
            "<4s6H3I5H2I", b"PK\x01\x02", 0x314, 20, flags, method, 0, 0,
            *sizes, len(name), len(extra), 0, 0, 0, (stat.S_IFREG | 0o644) << 16, offset,
        )
        directory += name + extra
    trailer = struct.pack(
        "<4s4H2IH", b"PK\x05\x06", 0, 0, len(names), len(names),
        len(directory), len(local), len(comment),
    )
    return bytes(local + directory + trailer + comment)


def changed(data, format_code, offset, value):
    result = bytearray(data)
    struct.pack_into("<" + format_code, result, offset, value)
    return bytes(result)


def findings(rules):
    return [(item["rule_id"], item["entry_index"]) for item in rules.findings()]


class ZipTests(unittest.TestCase):
    def scan(self, data, name="sample.zip", rules=None):
        if rules is None:
            rules = RuleEvaluator()
        return scan_zip(io.BytesIO(data), len(data), name, rules), findings(rules)

    def test_descriptor_signature_can_equal_crc_and_sizes(self):
        # Skip payload bytes using virtual offsets, as the structural reader does.
        word = 0x08074B50
        reader_type = RUNTIME["_ZipReader"]
        header = (20, 8, 0, 0, 0)
        local = struct.pack("<4s5H3I2H", b"PK\x03\x04", *header, 0, 0, 0, 1, 0)
        descriptor_start = len(local) + 1 + word
        for signed in (False, True):
            with self.subTest(signed=signed):
                descriptor = struct.pack("<I", word) * (4 if signed else 3)
                end = descriptor_start + len(descriptor)
                reader = reader_type(io.BytesIO(), end)
                regions = {0: local + b"a", descriptor_start: descriptor}

                def read(offset, length, boundary):
                    self.assertLessEqual(offset + length, boundary)
                    for start, data in regions.items():
                        if start <= offset and offset + length <= start + len(data):
                            return data[offset - start:offset - start + length]
                    self.fail(f"unexpected structural read at {offset}")

                with patch.object(reader, "read", side_effect=read):
                    self.assertEqual(reader.local_end(0, end, header, (word,) * 3, b"a"), end)

    def test_standard_library_stored_and_deflated_wheel(self):
        for method in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            with self.subTest(method=method):
                stream = io.BytesIO()
                with zipfile.ZipFile(stream, "w", compression=method) as archive:
                    archive.writestr("package/", b"")
                    archive.writestr("package/caf\u00e9.txt", b"synthetic example")
                self.assertEqual(self.scan(stream.getvalue(), "package.WHL"), (True, []))

    def test_empty_zip_and_maximum_archive_comment(self):
        for comment in (b"", b"x" * 65535):
            self.assertEqual(self.scan(fixture(comment=comment)), (True, []))

    def test_suffix_and_container_must_match(self):
        for data, name in ((fixture(), "sample.tar"), (b"", "sample.zip"),
                           (b"synthetic", "sample.whl")):
            with self.subTest(name=name), self.assertRaises(InvalidInput):
                self.scan(data, name)

    def test_path_rules_and_cp437(self):
        data = fixture(b"..\\outside", b"caf\x82", b"CAF\x90")
        self.assertEqual(self.scan(data), (True, [("R001", 0), ("R002", 2)]))

    def test_unix_modes_and_symlinks(self):
        data = fixture(b"link")
        central = data.index(b"PK\x01\x02")
        data = changed(data, "I", central + 38, (stat.S_IFLNK | 0o777) << 16)
        self.assertEqual(self.scan(data), (True, [("R003", 0), ("R004", 0)]))

    def test_links_and_setuid_count_for_every_creator_system(self):
        for creator in (0, 10, 11):
            for mode, expected in (
                (stat.S_IFLNK | 0o755, [("R003", 0)]),
                (stat.S_IFREG | 0o4755, [("R004", 0)]),
                (stat.S_IFREG | 0o666, []),
            ):
                with self.subTest(creator=creator, mode=oct(mode)):
                    data = fixture(b"entry")
                    central = data.index(b"PK\x01\x02")
                    data = changed(data, "H", central + 4, creator << 8 | 20)
                    data = changed(data, "I", central + 38, mode << 16)
                    self.assertEqual(self.scan(data), (True, expected))

    def test_special_and_conflicting_file_types_are_invalid(self):
        for name, attributes in (
            (b"fifo", stat.S_IFIFO << 16),
            (b"directory/", stat.S_IFREG << 16),
            (b"directory", stat.S_IFDIR << 16),
        ):
            data = fixture(name)
            with self.subTest(name=name), self.assertRaises(InvalidInput):
                self.scan(changed(data, "I", data.index(b"PK\x01\x02") + 38, attributes))

    def test_descriptors_with_and_without_signature(self):
        for signed in (False, True):
            with self.subTest(signed=signed):
                data = fixture(b"sample", flags=8, signed=signed)
                self.assertEqual(self.scan(data), (True, []))
                central = data.index(b"PK\x01\x02")
                with self.assertRaises(InvalidInput):
                    self.scan(changed(data, "I", central - 4, 7))

    def test_encryption_reserved_flags_and_bad_utf8_are_invalid(self):
        for data in (fixture(b"sample", flags=1), fixture(b"sample", flags=0x2000),
                     fixture(b"\xff", flags=0x800)):
            with self.assertRaises(InvalidInput):
                self.scan(data)

    def test_excluded_and_unknown_compression(self):
        for method in (12, 14, 93):
            with self.subTest(method=method):
                self.assertEqual(self.scan(fixture(b"sample", method=method)),
                                 (False, [("R007", 0)]))
        for method in (99, 65535):
            with self.assertRaises(InvalidInput):
                self.scan(fixture(b"sample", method=method))

    def test_truncated_or_ambiguous_trailers(self):
        data = fixture(b"sample")
        for malformed in (data[:-1], data + b"x", fixture(comment=fixture())):
            with self.assertRaises(InvalidInput):
                self.scan(malformed)

    def test_split_zip_and_zip64_fields(self):
        data = fixture(b"sample")
        end = len(data) - 22
        central = data.index(b"PK\x01\x02")
        for field, offset, value in (
            ("H", end + 4, 1), ("H", end + 8, 2),
            ("I", end + 12, 0xFFFFFFFF), ("H", central + 34, 1),
            ("I", central + 24, 0xFFFFFFFF), ("I", central + 42, 0xFFFFFFFF),
        ):
            with self.subTest(offset=offset), self.assertRaises(InvalidInput):
                self.scan(changed(data, field, offset, value))
        with self.assertRaises(InvalidInput):
            self.scan(fixture(b"sample", extra=struct.pack("<HHQ", 1, 8, 6)))

    def test_local_and_directory_headers_must_agree(self):
        data = fixture(b"sample")
        for field, offset, value in (
            ("B", 0, 0), ("H", 4, 10), ("H", 6, 8), ("H", 8, 8),
            ("H", 10, 1), ("I", 14, 1), ("I", 18, 5), ("I", 22, 5),
            ("H", 26, 1), ("B", 30, ord("X")),
        ):
            with self.subTest(offset=offset), self.assertRaises(InvalidInput):
                self.scan(changed(data, field, offset, value))

    def test_directory_record_extent_count_and_overlap(self):
        data = fixture(b"sample", b"sample")
        end = len(data) - 22
        central = data.index(b"PK\x01\x02")
        for malformed in (
            changed(data, "H", central + 32, 0xFFFF),
            changed(changed(data, "H", end + 8, 1), "H", end + 10, 1),
            changed(data, "I", central + 46 + len(b"sample") + 42, 0),
        ):
            with self.assertRaises(InvalidInput):
                self.scan(malformed)

    def test_corrected_offsets_do_not_allow_a_prefix(self):
        data = fixture(b"sample")
        central = data.index(b"PK\x01\x02")
        data = changed(data, "I", central + 42, 1)
        data = changed(data, "I", len(data) - 6, central + 1)
        with self.assertRaises(InvalidInput):
            self.scan(b"x" + data)

    def test_extra_field_boundaries_and_alternate_names(self):
        timestamp = struct.pack("<HHB", 0x5455, 1, 0)
        self.assertEqual(self.scan(fixture(b"sample", extra=timestamp)), (True, []))
        for extra in (timestamp[:-1], timestamp * 2, struct.pack("<HH", 0x7075, 0)):
            with self.assertRaises(InvalidInput):
                self.scan(fixture(b"sample", extra=extra))

    def test_count_and_input_size_early_stops(self):
        data = fixture(b"first", b"second")
        self.assertEqual(self.scan(data, rules=RuleEvaluator(max_count=1)),
                         (False, [("R006", 1)]))
        self.assertEqual(self.scan(data, rules=RuleEvaluator(max_size=len(data) - 1)),
                         (False, [("R005", None)]))
        self.assertEqual(self.scan(data, rules=RuleEvaluator(max_size=len(data), max_count=2)),
                         (True, []))

    def test_small_high_ratio_member_passes(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("data", bytes(1_048_576))
        self.assertEqual(self.scan(stream.getvalue()), (True, []))

    def test_declared_ratio_boundary(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr("sample", bytes(1_048_577))
        data = stream.getvalue()
        self.assertEqual(self.scan(data, rules=RuleEvaluator(max_ratio=1)), (True, []))
        self.assertEqual(self.scan(data, rules=RuleEvaluator(max_ratio="0.99")),
                         (False, [("R005", 0)]))

    def test_directory_metadata_and_record_budget_boundaries(self):
        data = fixture(b"x")
        for budget, required in (
            ("MAX_ZIP_DIRECTORY_BYTES", 47),
            ("MAX_METADATA_BYTES", 100),
            ("MAX_STRUCTURAL_RECORDS", 3),
        ):
            for cap in (required - 1, required, required + 1):
                with self.subTest(budget=budget, cap=cap), patch.dict(
                    scan_zip.__globals__, {budget: cap},
                ):
                    if cap < required:
                        with self.assertRaises(ParserBudget):
                            self.scan(data)
                    else:
                        self.assertEqual(self.scan(data), (True, []))

    def test_raw_name_budget_boundaries(self):
        with patch.dict(scan_zip.__globals__, {"MAX_RAW_NAME_BYTES": 4}):
            for name in (b"abc", b"abcd"):
                self.assertEqual(self.scan(fixture(name)), (True, []))
            with self.assertRaises(ParserBudget):
                self.scan(fixture(b"abcde"))

    def test_parser_error_retains_observed_findings(self):
        rules = RuleEvaluator()
        data = fixture(b"/first", b"second")
        with patch.dict(scan_zip.__globals__, {"MAX_STRUCTURAL_RECORDS": 4}):
            with self.assertRaises(ParserBudget):
                self.scan(data, rules=rules)
        self.assertEqual(findings(rules), [("R001", 0)])


if __name__ == "__main__":
    unittest.main()

