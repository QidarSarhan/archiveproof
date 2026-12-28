"""Check the structure of one local release archive."""

import argparse
import json
import os
import re
import stat
import struct
import sys
import unicodedata
import zlib
from fractions import Fraction
from pathlib import Path, PureWindowsPath
from typing import NamedTuple

VERSION = "0.4.1"
SCHEMA_VERSION = "1"
# Fixed text only: diagnostics never repeat a path or an argument.
USAGE_HINT = "Try: archiveproof scan FILE, or archiveproof scan --help"
INPUT_HINT = ("Check that the file exists and is a complete .zip, .whl, .tar, .tar.gz or .tgz, "
              "that neither it nor its folder is a link, and that the path has no '..'.")
FORMAT_HINT = ("This format is not supported. "
               "ArchiveProof reads .zip, .whl, .tar, .tar.gz and .tgz files.")

DEFAULT_MAX_SIZE = 2_147_483_648
DEFAULT_MAX_RATIO = 100
RATIO_THRESHOLD_BYTES = 1_048_576
DEFAULT_MAX_COUNT = 1_000_000

ZIP_SUFFIXES = (".zip", ".whl")
TAR_SUFFIXES = (".tar",)
GZIP_TAR_SUFFIXES = (".tar.gz", ".tgz")
EXCLUDED_TAR_COMPRESSION = (
    ((".tar.bz2", ".tbz", ".tbz2"), b"BZh"),
    ((".tar.xz", ".txz"), b"\xfd7zXZ\0"),
)
ZIP_METHODS = (0, 8)  # Stored and deflated.

MAX_ZIP_DIRECTORY_BYTES = 16_777_216
MAX_METADATA_BYTES = 67_108_864
MAX_TAR_EXTENSION_BYTES = 65_536
MAX_RAW_NAME_BYTES = 4_096
MAX_CANONICAL_NAME_BYTES = 4_096
MAX_STRUCTURAL_RECORDS = 2_000_000
MAX_PATH_NODES = 100_000
MAX_FINDINGS = 10_000
MAX_SHOWN_NAME = 200
TAR_READ_BYTES = 65_536

EXIT_INPUT = 253
EXIT_USAGE = 254
EXIT_INTERNAL = 255

# rule_id -> (severity, exit code, fixed detail)
RULES = {
    "R001": ("high", 1, "Member path is rooted, drive-qualified, or escapes the virtual root."),
    "R002": ("medium", 2, "Member path collides with another member or conflicts with a file prefix."),
    "R003": ("high", 3, "Member is a symbolic or hard link."),
    "R004": ("medium", 4, "Member has disallowed permission bits."),
    "R005": ("high", 5, "Input size, expanded size, or expansion ratio exceeds policy."),
    "R006": ("medium", 6, "Member count exceeds policy."),
    "R007": ("low", 7, "Archive uses disallowed compression."),
}


class InvalidInput(ValueError):
    """Input is invalid, malformed, or unsupported."""

    def __init__(self):
        super().__init__("INVALID_INPUT")


_WINDOWS_DEVICE = re.compile(
    r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9\u00b9\u00b2\u00b3]",
    re.IGNORECASE,
)


def _check_component(component):
    stem = component.split(".", 1)[0].rstrip(" ")
    if (
        not component
        or component.endswith((".", " "))
        or any(ord(char) < 32 or char in '<>:"|?*' for char in component)
        or _WINDOWS_DEVICE.fullmatch(stem)
    ):
        raise InvalidInput()


def _input_path(root, relative_file):
    if (
        not relative_file
        or relative_file.startswith(("/", "\\"))
        or not root
        or root.startswith(("//", "\\\\"))
        or "\0" in root
    ):
        raise InvalidInput()
    if os.name == "nt":
        components = re.split(r"[/\\]", relative_file)
    else:
        if "\\" in relative_file:
            raise InvalidInput()
        components = relative_file.split("/")
    for component in components:
        _check_component(component)

    if os.name == "nt":
        windows_root = PureWindowsPath(root)
        if windows_root.anchor and not re.fullmatch(r"[A-Za-z]:\\", windows_root.anchor):
            raise InvalidInput()
    root_path = Path(root)
    if ".." in root_path.parts:
        raise InvalidInput()
    root_path = root_path.absolute()
    if os.name == "nt" and not re.fullmatch(r"[A-Za-z]:\\", root_path.anchor):
        raise InvalidInput()
    if os.name == "nt":
        for component in root_path.parts[1:]:
            _check_component(component)
    return root_path.joinpath(*components)


def _check_windows_attributes(path):
    # Windows lstat can follow reparse points that are not name surrogates.
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    if path == path.parent:
        drive_type = kernel.GetDriveTypeW
        drive_type.argtypes = (wintypes.LPCWSTR,)
        drive_type.restype = wintypes.UINT
        # Removable, fixed, optical, and RAM drives are local drive types.
        if drive_type(str(path)) not in (2, 3, 5, 6):
            raise InvalidInput()
    get_attributes = kernel.GetFileAttributesW
    get_attributes.argtypes = (wintypes.LPCWSTR,)
    get_attributes.restype = wintypes.DWORD
    attributes = get_attributes(str(path))
    if attributes == 0xFFFFFFFF or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise InvalidInput()


def _reject_link(info):
    if stat.S_ISLNK(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise InvalidInput()


def _check_regular_file(info):
    _reject_link(info)
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_nlink", None) != 1:
        raise InvalidInput()


def _inspect_path(path, root):
    # The selected root defines the trust boundary. Ancestors above it may be
    # junctions (for example, an installed checkout or temporary directory),
    # and do not affect whether a member escapes the root. Check the root and
    # every component beneath it without resolving links.
    root = Path(root)
    try:
        relative = path.relative_to(root)
    except ValueError:
        raise InvalidInput() from None

    directory = root
    directories = [directory]
    for component in relative.parts[:-1]:
        directory = directory / component
        directories.append(directory)
    for directory in directories:
        if os.name == "nt":
            _check_windows_attributes(directory)
        info = directory.lstat()
        _reject_link(info)
        if not stat.S_ISDIR(info.st_mode):
            raise InvalidInput()
    if os.name == "nt":
        _check_windows_attributes(path)
    info = path.lstat()
    _check_regular_file(info)
    return info


def open_local_input(root, relative_file):
    """Return a read-only binary stream and its descriptor stat.

    The caller owns the stream and reads directly from it. Use a local root
    with trusted ancestors and no concurrent untrusted writers.
    """
    try:
        path = _input_path(os.fspath(root), os.fspath(relative_file))
        root_path = Path(os.fspath(root)).absolute()
        before = _inspect_path(path, root_path)
        flags = os.O_RDONLY
        for flag in ("O_BINARY", "O_NOFOLLOW", "O_NONBLOCK"):
            flags |= getattr(os, flag, 0)
        descriptor = os.open(path, flags)
        try:
            opened = os.fstat(descriptor)
            _check_regular_file(opened)
            after = _inspect_path(path, root_path)
            if not opened.st_ino or not all(
                os.path.samestat(opened, observed) for observed in (before, after)
            ):
                raise InvalidInput()
            stream = os.fdopen(descriptor, "rb")
        except BaseException:
            os.close(descriptor)
            raise
    except (OSError, TypeError, ValueError):
        raise InvalidInput() from None
    return stream, opened


class ParserBudget(ValueError):
    """A fixed parser budget was exhausted."""

    def __init__(self):
        super().__init__("PARSER_BUDGET")


def _check_name_bytes(name):
    if len(name) > MAX_CANONICAL_NAME_BYTES:
        raise ParserBudget()
    try:
        size = len(name.encode("utf-8"))
    except UnicodeEncodeError:
        raise InvalidInput() from None
    if size > MAX_CANONICAL_NAME_BYTES:
        raise ParserBudget()


def normalize_member_name(name):
    """Return a collision key, or None for an R001 path.

    Readers supply decoded names before library rewriting and enforce the
    raw byte budget at decoding. Components stay in a virtual namespace.
    """
    _check_name_bytes(name)
    if not name or "\0" in name:
        raise InvalidInput()
    if name.startswith(("/", "\\")):
        return None

    components = []
    # Reuse validated components only within this byte-limited member name.
    normalized = {}
    for component in re.split(r"[/\\]", name):
        if component in ("", "."):
            continue
        if component == "..":
            if not components:
                return None
            components.pop()
            continue
        if not components and re.match(r"[A-Za-z]:", component):
            return None
        if component not in normalized:
            if component.startswith(" "):
                raise InvalidInput()
            _check_component(component)
            folded = unicodedata.normalize("NFC", component).casefold()
            normalized[component] = unicodedata.normalize("NFC", folded)
        components.append(normalized[component])

    _check_name_bytes("/".join(components))
    return tuple(components)


class Member(NamedTuple):
    """Normalized record from a reader with validated size and mode fields."""

    path: tuple[str, ...] | None
    kind: str  # file, directory, symlink, or hardlink
    mode: int = 0
    size: int = 0
    compressed_size: int | None = None  # ZIP only


class _PathNode:
    __slots__ = ("children", "kind")

    def __init__(self):
        self.children = {}
        self.kind = None


def _safe_name(name):
    """Return a short ASCII form that cannot control a terminal or a log."""
    if len(name) > MAX_SHOWN_NAME:
        half = MAX_SHOWN_NAME // 2
        name, tail = name[:half], name[-half:]
    else:
        tail = None
    parts = ["".join(
        character if " " <= character <= "~" and character not in '"\\'
        else character.encode("unicode_escape").decode("ascii") if character != '"' else '\\"'
        for character in part
    ) for part in (name, tail) if part is not None]
    return '"' + '" ... "'.join(parts) + '"'


class RuleEvaluator:
    """Evaluate normalized records in archive order and retain bounded findings."""

    def __init__(
        self, max_size=DEFAULT_MAX_SIZE, max_ratio=DEFAULT_MAX_RATIO,
        max_count=DEFAULT_MAX_COUNT, allow_permissions=False, deny_exec=False,
        keep_names=False,
    ):
        # Names of entries with findings, for text output only.
        self.names = {} if keep_names else None
        self.current_name = None
        self.max_size = max_size
        self.max_count = max_count
        ratio = max_ratio if isinstance(max_ratio, Fraction) else Fraction(str(max_ratio))
        self._ratio_numerator = ratio.numerator
        self._ratio_denominator = ratio.denominator
        self._allow_permissions = allow_permissions
        self._deny_exec = deny_exec
        self._findings = []
        self._root = _PathNode()
        self._path_nodes = 0
        self._count = 0
        self._expanded = 0
        self._compressed = 0

    def _record(self, rule_id, index=None):
        if len(self._findings) >= MAX_FINDINGS:
            raise ParserBudget()
        severity, code, detail = RULES[rule_id]
        if self.names is not None and index is not None and index not in self.names:
            self.names[index] = _safe_name(self.current_name)
        self._findings.append({
            "rule_id": rule_id,
            "severity": severity,
            "detail": detail,
            "entry_index": index,
            "exit_code": code,
            "suppressed": rule_id == "R004" and self._allow_permissions,
        })

    def findings(self):
        return sorted(self._findings, key=lambda finding: (
            finding["exit_code"],
            -1 if finding["entry_index"] is None else finding["entry_index"],
            finding["detail"],
        ))

    def _track_path(self, path, kind):
        node = self._root
        conflict = False
        for component in path:
            if node.kind not in (None, "directory"):
                conflict = True
            child = node.children.get(component)
            if child is None:
                if self._path_nodes >= MAX_PATH_NODES:
                    raise ParserBudget()
                child = node.children[component] = _PathNode()
                self._path_nodes += 1
            node = child
        conflict = conflict or node.kind is not None or (
            kind != "directory" and bool(node.children)
        )
        # Preserve a non-directory prefix even after a duplicate directory.
        if node.kind in (None, "directory"):
            node.kind = kind
        return conflict

    def _ratio_exceeded(self, expanded, compressed):
        return (expanded > RATIO_THRESHOLD_BYTES
                and expanded * self._ratio_denominator > compressed * self._ratio_numerator)

    def check_input_size(self, size):
        if size > self.max_size:
            self._record("R005")
            return True
        return False

    def check_tar_stream(self, expanded, compressed=None):
        """Check cumulative TAR bytes. For gzip, pass the input file size."""
        if expanded > self.max_size or (
            compressed is not None and self._ratio_exceeded(expanded, compressed)
        ):
            self._record("R005")
            return True
        return False

    def disallowed_compression(self, index=None):
        """Record a recognized excluded method at archive or member scope."""
        self._record("R007", index)

    def add_member(self, member):
        """Check one record. Return true when a policy limit requires stopping."""
        if member.kind not in ("file", "directory", "symlink", "hardlink"):
            raise InvalidInput()
        if member.path == () and member.kind != "directory":
            raise InvalidInput()

        index = self._count
        self._count += 1
        if member.path is None:
            self._record("R001", index)
        elif self._track_path(member.path, member.kind):
            self._record("R002", index)
        if member.kind in ("symlink", "hardlink"):
            self._record("R003", index)
        forbidden = stat.S_ISUID | stat.S_ISGID | stat.S_IWOTH
        if self._deny_exec and member.kind == "file":
            forbidden |= stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
        if member.mode & forbidden:
            self._record("R004", index)

        self._expanded += member.size
        size_exceeded = self._expanded > self.max_size
        if member.compressed_size is not None:
            self._compressed += member.compressed_size
            size_exceeded = (
                size_exceeded
                or self._ratio_exceeded(member.size, member.compressed_size)
                or self._ratio_exceeded(self._expanded, self._compressed)
            )
        if size_exceeded:
            self._record("R005", index)
        count_exceeded = self._count > self.max_count
        if count_exceeded:
            self._record("R006", index)
        return size_exceeded or count_exceeded


_ZIP_END = struct.Struct("<4s4H2IH")
_ZIP_CENTRAL = struct.Struct("<4s6H3I5H2I")
_ZIP_LOCAL = struct.Struct("<4s5H3I2H")
_ZIP_DESCRIPTOR = struct.Struct("<3I")
_ZIP_EXCLUDED_METHODS = {1, 2, 3, 4, 5, 6, 9, 10, 12, 14, 18, 19, 20, 93, 94, 95, 96, 97, 98}


class _ZipReader:
    def __init__(self, stream, size):
        self.stream = stream
        self.size = size
        self.metadata = 0
        self.records = 0

    def read(self, offset, length, end):
        if offset < 0 or offset + length > end:
            raise InvalidInput()
        try:
            self.stream.seek(offset)
            data = self.stream.read(length)
        except OSError:
            raise InvalidInput() from None
        if len(data) != length:
            raise InvalidInput()
        return data

    def charge(self, length, records=0):
        self.metadata += length
        self.records += records
        if self.metadata > MAX_METADATA_BYTES or self.records > MAX_STRUCTURAL_RECORDS:
            raise ParserBudget()

    def directory(self):
        # Bound trailer discovery by the maximum 16-bit ZIP comment length.
        start = max(0, self.size - _ZIP_END.size - 0xFFFF)
        tail = self.read(start, self.size - start, self.size)
        trailer = None
        position = tail.find(b"PK\x05\x06")
        while 0 <= position <= len(tail) - _ZIP_END.size:
            fields = _ZIP_END.unpack_from(tail, position)
            if position + _ZIP_END.size + fields[-1] == len(tail):
                if trailer is not None:
                    raise InvalidInput()
                trailer = (start + position, fields)
            position = tail.find(b"PK\x05\x06", position + 1)
        if trailer is None:
            raise InvalidInput()

        end, (_, disk, directory_disk, disk_count, count, size, offset, comment) = trailer
        if (
            disk or directory_disk or disk_count != count or count == 0xFFFF
            or size == 0xFFFFFFFF or offset == 0xFFFFFFFF
            or offset + size != end or count * _ZIP_CENTRAL.size > size
        ):
            raise InvalidInput()
        if size > MAX_ZIP_DIRECTORY_BYTES or count + 1 > MAX_STRUCTURAL_RECORDS:
            raise ParserBudget()
        self.charge(size + _ZIP_END.size + comment, 1)
        return offset, end, count

    def check_extra(self, offset, length, end):
        extra = self.read(offset, length, end)
        position = 0
        seen = set()
        while position < len(extra):
            self.charge(0, 1)
            if len(extra) - position < 4:
                raise InvalidInput()
            tag, length = struct.unpack_from("<2H", extra, position)
            position += 4 + length
            # Accept only opaque timestamps and owner IDs. Alternate names and
            # sizes can change how downstream readers interpret the archive.
            if position > len(extra) or tag not in (0x000A, 0x5455, 0x7875) or tag in seen:
                raise InvalidInput()
            seen.add(tag)

    def local_end(self, offset, end, header, sizes, name):
        self.charge(_ZIP_LOCAL.size, 1)
        fields = _ZIP_LOCAL.unpack(self.read(offset, _ZIP_LOCAL.size, end))
        signature = fields[0]
        local_sizes = fields[6:9]
        name_size, extra_size = fields[9:]
        if signature != b"PK\x03\x04" or fields[1:6] != header or name_size != len(name):
            raise InvalidInput()
        descriptor = bool(header[1] & 8)
        for local, central in zip(local_sizes, sizes):
            if local != central and (not descriptor or local != 0):
                raise InvalidInput()
        self.charge(name_size + extra_size)
        start = offset + _ZIP_LOCAL.size
        if self.read(start, name_size, end) != name:
            raise InvalidInput()
        self.check_extra(start + name_size, extra_size, end)
        payload_end = start + name_size + extra_size + sizes[1]
        if payload_end > end:
            raise InvalidInput()
        if not descriptor:
            return payload_end

        self.charge(_ZIP_DESCRIPTOR.size, 1)
        raw = self.read(payload_end, _ZIP_DESCRIPTOR.size, end)
        descriptor_end = payload_end + _ZIP_DESCRIPTOR.size
        # In the ambiguous case the fourth word is the descriptor signature,
        # which cannot start a valid next local record.
        if (
            descriptor_end + 4 <= end
            and raw[:4] == b"PK\x07\x08"
            and raw[4:] == struct.pack("<2I", *sizes[:2])
        ):
            final_word = self.read(descriptor_end, 4, end)
            if final_word == struct.pack("<I", sizes[2]):
                self.charge(4)
                return descriptor_end + 4
        if _ZIP_DESCRIPTOR.unpack(raw) == sizes:
            return descriptor_end
        raise InvalidInput()


def _zip_kind(name, creator, attributes, expanded):
    mode = attributes >> 16
    if creator >> 8 not in (3, 19):
        # These bits are officially unused here, but some extractors apply them
        # anyway. Keep links and setuid or setgid. Windows tools also store
        # ordinary permissions, which would only add false R004 findings.
        mode = mode if stat.S_ISLNK(mode) else mode & (stat.S_ISUID | stat.S_ISGID)
    file_type = stat.S_IFMT(mode)
    directory = name.endswith((b"/", b"\\")) or bool(attributes & 0x10)
    if file_type == stat.S_IFDIR:
        directory = True
    elif file_type not in (0, stat.S_IFREG, stat.S_IFLNK) or (directory and file_type):
        raise InvalidInput()
    if directory:
        if expanded:
            raise InvalidInput()
        return "directory", mode
    return ("symlink" if file_type == stat.S_IFLNK else "file"), mode


def scan_zip(stream, size, relative_file, rules):
    """Scan ZIP or wheel metadata on the opened stream and return completeness.

    The caller retains the evaluator and stream. InvalidInput and ParserBudget
    preserve findings already recorded on the evaluator.
    """
    if not relative_file.lower().endswith(ZIP_SUFFIXES):
        raise InvalidInput()
    if rules.check_input_size(size):
        return False
    reader = _ZipReader(stream, size)
    directory_start, directory_end, count = reader.directory()
    position = directory_start
    ranges = []
    complete = True
    for index in range(count):
        reader.charge(0, 1)
        fields = _ZIP_CENTRAL.unpack(reader.read(position, _ZIP_CENTRAL.size, directory_end))
        signature, creator = fields[:2]
        header = fields[2:7]
        _, flags, method, _, _ = header
        sizes = fields[7:10]
        _, compressed, expanded = sizes
        name_size, extra_size, comment, disk, _, attributes, offset = fields[10:]
        allowed_flags = 0x808 | (6 if method in (6, 8, 9, 14) else 0)
        if (
            signature != b"PK\x01\x02" or disk or flags & ~allowed_flags
            or offset == 0xFFFFFFFF or 0xFFFFFFFF in (compressed, expanded)
            or (method == 0 and compressed != expanded)
            or (method not in ZIP_METHODS and method not in _ZIP_EXCLUDED_METHODS)
        ):
            raise InvalidInput()
        if name_size > MAX_RAW_NAME_BYTES:
            raise ParserBudget()
        name_start = position + _ZIP_CENTRAL.size
        position = name_start + name_size + extra_size + comment
        if position > directory_end:
            raise InvalidInput()
        name = reader.read(name_start, name_size, directory_end)
        reader.check_extra(name_start + name_size, extra_size, directory_end)
        local_end = reader.local_end(offset, directory_start, header, sizes, name)
        ranges.append((offset, local_end))
        try:
            decoded = name.decode("utf-8" if flags & 0x800 else "cp437")
        except UnicodeDecodeError:
            raise InvalidInput() from None
        kind, mode = _zip_kind(name, creator, attributes, expanded)
        path = normalize_member_name(decoded)
        rules.current_name = decoded
        if method not in ZIP_METHODS:
            rules.disallowed_compression(index)
            complete = False
        if rules.add_member(Member(path, kind, mode, expanded, compressed)):
            return False

    if position != directory_end:
        raise InvalidInput()
    expected = 0
    for start, end in sorted(ranges):
        if start != expected:
            raise InvalidInput()
        expected = end
    if expected != directory_start:
        raise InvalidInput()
    return complete


_TAR_BLOCK = 512
_TAR_ZERO_BLOCK = bytes(_TAR_BLOCK)
_TAR_TYPES = {
    b"\0": "file", b"0": "file", b"5": "directory",
    b"2": "symlink", b"1": "hardlink",
}
_TAR_EXTENSIONS = {b"x", b"L", b"K"}


class _TarPolicyStop(Exception):
    """The expanded stream crossed a policy threshold."""


class _TarReader:
    def __init__(self, stream, size, rules, compressed):
        self.stream = stream
        self.remaining = size
        self.compressed_size = size if compressed else None
        self.decoder = zlib.decompressobj(31) if compressed else None
        self.pending = b""
        self.expanded = 0
        self.metadata = 0
        self.records = 0
        self.rules = rules

    def charge(self, size, records=0):
        self.metadata += size
        self.records += records
        if self.metadata > MAX_METADATA_BYTES or self.records > MAX_STRUCTURAL_RECORDS:
            raise ParserBudget()

    def _raw(self, count):
        count = min(count, self.remaining)
        if not count:
            return b""
        data = self.stream.read(count)
        if len(data) != count:
            raise InvalidInput()
        self.remaining -= count
        return data

    def _inflate(self, count):
        while not self.decoder.eof:
            source = self.pending or self._raw(TAR_READ_BYTES)
            chunk = self.decoder.decompress(source, count)
            self.pending = self.decoder.unconsumed_tail
            if chunk:
                return chunk
            if not source and not self.decoder.eof:
                raise InvalidInput()
        if self.decoder.unused_data or self.remaining:
            raise InvalidInput()
        return b""

    def read(self, count):
        count = min(count, TAR_READ_BYTES)
        data = self._raw(count) if self.decoder is None else self._inflate(count)
        self.expanded += len(data)
        if self.rules.check_tar_stream(self.expanded, self.compressed_size):
            raise _TarPolicyStop()
        return data

    def exact(self, count, *, allow_eof=False):
        data = bytearray()
        while len(data) < count:
            chunk = self.read(count - len(data))
            if not chunk:
                if allow_eof and not data:
                    return b""
                raise InvalidInput()
            data.extend(chunk)
        return bytes(data)

    def header(self, *, allow_eof=False):
        block = self.exact(_TAR_BLOCK, allow_eof=allow_eof)
        if block:
            self.charge(_TAR_BLOCK, 1)
        return block

    def skip_payload(self, size):
        while size:
            chunk = self.read(size)
            if not chunk:
                raise InvalidInput()
            size -= len(chunk)


def _tar_octal(field):
    value = field.strip(b" ").rstrip(b"\0 ")
    if not re.fullmatch(rb"[0-7]+", value):
        raise InvalidInput()
    return int(value, 8)


def _tar_field(field):
    value, _, tail = field.partition(b"\0")
    if any(tail):
        raise InvalidInput()
    return value


def _tar_name(raw):
    if len(raw) > MAX_RAW_NAME_BYTES:
        raise ParserBudget()
    if not raw or b"\0" in raw:
        raise InvalidInput()
    name = raw.decode("utf-8")
    _check_name_bytes(name)
    return name


def _tar_header(block):
    checksum = sum(block[:148]) + 8 * ord(" ") + sum(block[156:])
    if checksum != _tar_octal(block[148:156]):
        raise InvalidInput()
    name = _tar_field(block[:100])
    magic = block[257:265]
    if magic == b"ustar\x0000":
        prefix = _tar_field(block[345:500])
        if prefix:
            name = prefix + b"/" + name
        reserved = block[500:]
    elif magic == b"ustar  \0":
        # Old GNU headers can hold times where POSIX holds the name prefix. GNU
        # tar ignores that area but Python's tarfile joins it to the name.
        reserved = block[345:]
    elif magic == bytes(8):
        reserved = block[257:]
    else:
        raise InvalidInput()
    if any(reserved):
        raise InvalidInput()
    return (block[156:157], name, _tar_field(block[157:257]),
            _tar_octal(block[100:108]), _tar_octal(block[124:136]))


_PAX_NAMES = (b"path", b"linkpath")
_PAX_TIMES = (b"mtime", b"atime", b"ctime")
_PAX_IDS = (b"uid", b"gid")
_PAX_KEYS = _PAX_NAMES + _PAX_TIMES + _PAX_IDS + (b"uname", b"gname", b"comment")


def _tar_extension(kind, payload):
    if kind in (b"L", b"K"):
        if not payload.endswith(b"\0"):
            raise InvalidInput()
        key = b"path" if kind == b"L" else b"linkpath"
        return {key: _tar_name(payload[:-1])}

    fields = {}
    offset = 0
    while offset < len(payload):
        space = payload.find(b" ", offset, offset + 7)
        digits = payload[offset:space] if space != -1 else b""
        if not re.fullmatch(rb"[1-9][0-9]{0,4}", digits):
            raise InvalidInput()
        end = offset + int(digits)
        if not space + 2 < end <= len(payload) or payload[end - 1:end] != b"\n":
            raise InvalidInput()
        key, _, value = payload[space + 1:end - 1].partition(b"=")
        if key not in _PAX_KEYS or key in fields:
            raise InvalidInput()
        # Bound and validate every value, even when it cannot affect the member.
        fields[key] = _tar_name(value)
        if key in _PAX_TIMES and not re.fullmatch(rb"[+-]?[0-9]+(?:\.[0-9]+)?", value):
            raise InvalidInput()
        if key in _PAX_IDS and not re.fullmatch(rb"[0-9]+", value):
            raise InvalidInput()
        offset = end
    if not fields:
        raise InvalidInput()
    return {key: fields[key] for key in _PAX_NAMES if key in fields}


def _scan_tar_records(reader, rules):
    overrides = {}
    extensions = set()
    while True:
        block = reader.header()
        if block == _TAR_ZERO_BLOCK:
            if extensions or reader.header() != _TAR_ZERO_BLOCK:
                raise InvalidInput()
            block = reader.header(allow_eof=True)
            while block == _TAR_ZERO_BLOCK:
                block = reader.header(allow_eof=True)
            if block:
                raise InvalidInput()
            return True

        typeflag, raw_name, raw_target, mode, size = _tar_header(block)
        padding = -size % _TAR_BLOCK
        if typeflag in _TAR_EXTENSIONS:
            if size > MAX_TAR_EXTENSION_BYTES:
                raise ParserBudget()
            if raw_target or typeflag in extensions:
                raise InvalidInput()
            reader.charge(size + padding)
            fields = _tar_extension(typeflag, reader.exact(size))
            if overrides.keys() & fields.keys() or any(reader.exact(padding)):
                raise InvalidInput()
            overrides.update(fields)
            extensions.add(typeflag)
            continue

        kind = _TAR_TYPES.get(typeflag)
        if kind is None or (kind != "file" and size):
            raise InvalidInput()
        name = overrides[b"path"] if b"path" in overrides else _tar_name(raw_name)
        path = normalize_member_name(name)
        rules.current_name = name
        # Writers cut a long name to the full 100-byte field, so the cut can fall
        # right after a slash. Any other trailing slash on a file is ambiguous.
        cut_name = (b"path" in overrides and raw_name == block[:100]
                    and len(name) > 100 and name.encode("utf-8").startswith(raw_name))
        if path is not None and kind == "file" and (
            name.endswith("/") or (raw_name.endswith(b"/") and not cut_name)
        ):
            raise InvalidInput()
        if kind in ("symlink", "hardlink"):
            if b"linkpath" not in overrides:
                _tar_name(raw_target)
        elif raw_target or b"linkpath" in overrides:
            raise InvalidInput()
        if rules.add_member(Member(path, kind, mode, size)):
            return False
        reader.skip_payload(size)
        if any(reader.exact(padding)):
            raise InvalidInput()
        overrides.clear()
        extensions.clear()


def scan_tar(stream, size, relative_file, rules):
    """Scan TAR records on an opened stream and return scan completeness."""
    suffix = relative_file.lower()
    plain = suffix.endswith(TAR_SUFFIXES)
    compressed = suffix.endswith(GZIP_TAR_SUFFIXES)
    expected = next(
        (magic for names, magic in EXCLUDED_TAR_COMPRESSION if suffix.endswith(names)),
        None,
    )
    if not (plain or compressed or expected):
        raise InvalidInput()
    if rules.check_input_size(size):
        return False
    try:
        stream.seek(0)
        prefix_size = min(size, 6)
        if prefix_size <= 0:
            raise InvalidInput()
        prefix = stream.read(prefix_size)
        if len(prefix) != prefix_size:
            raise InvalidInput()
        if expected:
            if not prefix.startswith(expected):
                raise InvalidInput()
            rules.disallowed_compression()
            return False
        if compressed != prefix.startswith(b"\x1f\x8b"):
            raise InvalidInput()
        stream.seek(0)
        return _scan_tar_records(_TarReader(stream, size, rules, compressed), rules)
    except _TarPolicyStop:
        return False
    except (OSError, UnicodeDecodeError, zlib.error):
        raise InvalidInput() from None


class _UsageError(ValueError):
    pass


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        # argparse diagnostics can include caller-controlled arguments.
        raise _UsageError()


def _policy_limit(value, maximum, *, decimal=False):
    pattern = r"[+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)" if decimal else r"[+]?[0-9]+"
    if not re.fullmatch(pattern, value):
        raise _UsageError()
    try:
        limit = Fraction(value) if decimal else int(value)
    except ValueError:
        raise _UsageError() from None
    if not 0 < limit <= maximum:
        raise _UsageError()
    return limit


def _scan_format(relative_file):
    suffix = relative_file.lower()
    if suffix.endswith(ZIP_SUFFIXES):
        return "wheel" if suffix.endswith(".whl") else "zip", scan_zip
    if suffix.endswith(GZIP_TAR_SUFFIXES):
        return "tar.gz", scan_tar
    if suffix.endswith(TAR_SUFFIXES) or any(
        suffix.endswith(names) for names, _ in EXCLUDED_TAR_COMPRESSION
    ):
        return "tar", scan_tar
    raise InvalidInput()


def _scan_report(root, relative_file, rules):
    archive_format = None
    complete = False
    error = None
    try:
        stream, info = open_local_input(root, relative_file)
        with stream:
            archive_format, scanner = _scan_format(relative_file)
            complete = scanner(stream, info.st_size, relative_file, rules)
            final = os.fstat(stream.fileno())
            root_path = Path(os.fspath(root)).absolute()
            selected = _inspect_path(
                _input_path(os.fspath(root), os.fspath(relative_file)), root_path
            )
            for current in (final, selected):
                # On Windows, lstat reports creation time in st_ctime while
                # fstat reports change time, so compare ctime only fstat-to-fstat.
                same_kind = current is final or os.name != "nt"
                if (not os.path.samestat(info, current)
                        or info.st_size != current.st_size
                        or info.st_mtime_ns != current.st_mtime_ns
                        or (same_kind and info.st_ctime_ns != current.st_ctime_ns)):
                    raise InvalidInput()
    except (InvalidInput, OSError):
        error, exit_code = "INVALID_INPUT", EXIT_INPUT
    except ParserBudget:
        error, exit_code = "PARSER_BUDGET", EXIT_INPUT
    except Exception:
        error, exit_code = "INTERNAL_ERROR", EXIT_INTERNAL

    findings = rules.findings()
    if error is None:
        exit_code = next(
            (finding["exit_code"] for finding in findings if not finding["suppressed"]),
            0,
        )
        if not complete and not exit_code:
            error, exit_code = "INTERNAL_ERROR", EXIT_INTERNAL

    status = "error" if error else ("blocked" if exit_code else "pass")
    return {
        "schema_version": SCHEMA_VERSION,
        "format": archive_format,
        "status": status,
        "complete": complete and error is None,
        "findings": findings,
        "error": error,
        "exit_code": exit_code,
    }


def _known_suffix(relative_file):
    try:
        _scan_format(relative_file)
    except InvalidInput:
        return False
    return True


def _emit_report(report, output, relative_file, names=None):
    if report["error"]:
        print(report["error"], file=sys.stderr)
        if report["error"] == "INVALID_INPUT" and output is None:
            print(INPUT_HINT if _known_suffix(relative_file) else FORMAT_HINT, file=sys.stderr)
    if output == "quiet":
        return
    if output == "json":
        print(json.dumps(report))
        return
    if output == "ndjson":
        for finding in report["findings"]:
            print(json.dumps({"type": "finding", **finding}))
        summary = {key: value for key, value in report.items() if key != "findings"}
        print(json.dumps({"type": "summary", **summary}))
        return

    labels = {"pass": "policy passed", "blocked": "policy blocked", "error": "scan error"}
    complete = "true" if report["complete"] else "false"
    print(f"{labels[report['status']]} (complete={complete}, exit={report['exit_code']})")
    for finding in report["findings"]:
        index = finding["entry_index"]
        location = "archive" if index is None else f"entry {index}"
        waiver = ", suppressed" if finding["suppressed"] else ""
        print(f"{finding['rule_id']} ({finding['severity']}, {location}{waiver}) "
              f"{finding['detail']}")
        if names is not None and index in names:
            print(f"  name: {names[index]}")


def _add_output_options(command):
    output = command.add_mutually_exclusive_group()
    for mode in ("json", "ndjson", "quiet"):
        output.add_argument(f"--{mode}", dest="output", action="store_const", const=mode)


def _split_path(path):
    # Without --root, the archive's own folder is the scan root.
    folder, name = os.path.split(path)
    return folder or os.curdir, name


def main(argv=None):
    parser = _ArgumentParser(prog="archiveproof", description=__doc__, allow_abbrev=False)
    parser.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    commands = parser.add_subparsers(dest="command", required=True)
    scan = commands.add_parser("scan", allow_abbrev=False, help="Scan one local archive.")
    scan.add_argument("--root", metavar="DIR",
                      help="Trusted folder that contains FILE. Without it, the archive's own "
                           "folder is used. With it, FILE must be relative to DIR.")
    scan.add_argument("file", metavar="FILE", help="The .zip, .whl, .tar, .tar.gz or .tgz to check.")
    _add_output_options(scan)
    scan.add_argument("--max-size", metavar="BYTES", default=str(DEFAULT_MAX_SIZE))
    scan.add_argument("--max-ratio", metavar="DECIMAL", default=str(DEFAULT_MAX_RATIO),
                      help="Expansion ratio limit above 1 MiB (default: %(default)s).")
    scan.add_argument("--max-count", metavar="INT", default=str(DEFAULT_MAX_COUNT))
    scan.add_argument("--deny-exec", action="store_true",
                      help="Also report R004 for any execute bit on a regular file.")
    scan.add_argument("--allow-rule", choices=("R004",))
    scan.add_argument("--show-names", action="store_true",
                      help="In text output, print the escaped name of each entry with a finding.")
    demo = commands.add_parser("demo", allow_abbrev=False, help="Scan a bundled synthetic ZIP.")
    demo.add_argument("--stage", choices=("flagged", "baseline"), default="flagged")
    _add_output_options(demo)
    explain = commands.add_parser("explain", allow_abbrev=False, help="Explain one rule.")
    explain.add_argument("rule_id", choices=tuple(RULES))
    try:
        if argv is None and hasattr(sys.stdout, "reconfigure") and not sys.stdout.isatty():
            sys.stdout.reconfigure(encoding="utf-8")
        args = parser.parse_args(argv)
        if args.command == "explain":
            severity, code, detail = RULES[args.rule_id]
            print(f"{args.rule_id} ({severity}, exit={code}) {detail}")
            return 0

        names = None
        if args.command == "demo":
            root = Path(__file__).absolute().parents[1] / "assets" / "demo"
            name = f"sample-{args.stage}.zip"
            report = _scan_report(root, name, RuleEvaluator())
        else:
            rules = RuleEvaluator(
                max_size=_policy_limit(args.max_size, DEFAULT_MAX_SIZE),
                max_ratio=_policy_limit(args.max_ratio, DEFAULT_MAX_RATIO, decimal=True),
                max_count=_policy_limit(args.max_count, DEFAULT_MAX_COUNT),
                allow_permissions=args.allow_rule == "R004",
                deny_exec=args.deny_exec,
                keep_names=args.show_names,
            )
            if args.show_names and args.output is not None:
                raise _UsageError()
            names = rules.names
            root, name = _split_path(args.file) if args.root is None else (args.root, args.file)
            report = _scan_report(root, name, rules)
        _emit_report(report, args.output, name, names)
        return report["exit_code"]
    except _UsageError:
        print("INVALID_USAGE", file=sys.stderr)
        arguments = sys.argv[1:] if argv is None else argv
        if not {"--json", "--ndjson", "--quiet"}.intersection(arguments):
            print(USAGE_HINT, file=sys.stderr)
        return EXIT_USAGE
    except Exception:
        print("INTERNAL_ERROR", file=sys.stderr)
        return EXIT_INTERNAL


if __name__ == "__main__":
    raise SystemExit(main())
