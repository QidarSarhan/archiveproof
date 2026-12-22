"""Measure fresh ArchiveProof CLI processes on synthetic archives (JSON lines).

Run from a checkout with about 3 GiB free. The generator runs outside the
measured process. The full matrix includes deliberately unsupported inputs.
"""

import argparse
import bz2
import gzip
import json
import lzma
import os
import random
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCANNER = ROOT / "skills/archiveproof/scripts/archiveproof.py"
MIB = 1024 * 1024


def windows_peak(process):
    """Query the retained process handle after exit, even for very short runs."""
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("pool_and_pagefile", ctypes.c_size_t * 6),
        ]

    query = ctypes.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    query.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
    query.restype = wintypes.BOOL
    counters = Counters()
    # Popen owns the handle until the object is released. Reopening by PID
    # after wait() can race PID reuse.
    if not query(int(process._handle), ctypes.byref(counters), ctypes.sizeof(counters)):
        raise ctypes.WinError(ctypes.get_last_error())
    return counters.PeakWorkingSetSize


# RUSAGE_CHILDREN is a high-water mark across all reaped children. Give each
# sample its own lightweight parent. Exclude that parent's startup from timing.
POSIX_HELPER = """
import json, resource, subprocess, sys, time
start = time.perf_counter()
p = subprocess.run(sys.argv[1:], capture_output=True)
elapsed = time.perf_counter() - start
rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
print(json.dumps([p.returncode, p.stdout.decode(), p.stderr.decode(), elapsed,
                  rss if sys.platform == 'darwin' else rss * 1024]))
"""


def measure(path, expected):
    command = [sys.executable, "-I", "-B"]
    if path is None:
        command += ["-c", "pass"]
    else:
        command += [str(SCANNER), "scan", "--root", str(path.parent), "--json", "--", path.name]
    if os.name == "nt":
        start = time.perf_counter()
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
            stdout, stderr = child.communicate()
            elapsed = time.perf_counter() - start
            code, peak = child.returncode, windows_peak(child)
    else:
        helper = [sys.executable, "-I", "-S", "-c", POSIX_HELPER, *command]
        code, stdout, stderr, elapsed, peak = json.loads(subprocess.check_output(helper))

    if path is None:
        valid = code == 0 and not stdout and not stderr
    else:
        report = json.loads(stdout)
        rules = [finding["rule_id"] for finding in report["findings"]]
        outcome = report["error"] or (rules[0] if rules else report["status"])
        valid = (outcome == expected and report["complete"] == (expected == "pass")
                 and code == report["exit_code"] == {"pass": 0, "R007": 7}.get(expected, 253))
    if not valid or peak <= 0:
        raise RuntimeError((command, code, stdout, stderr, peak))
    return peak, elapsed


def benchmark(path, case, count, size, expected, runs):
    samples = [measure(path, expected) for _ in range(runs)]
    peaks, seconds = zip(*samples)
    return {
        "file": path.name if path else "interpreter", "case": case,
        "entries": count, "payload_bytes": size, "input_bytes": path.stat().st_size if path else 0,
        "outcome": expected, "peak_bytes": peaks, "seconds": seconds,
        "median_bytes": statistics.median(peaks), "max_bytes": max(peaks),
        "median_seconds": statistics.median(seconds), "max_seconds": max(seconds),
    }


def write_payload(stream, size):
    # More than 32 KiB between bursts keeps DEFLATE below the 100:1 policy.
    block = random.Random(42).randbytes(2048) + bytes(65536 - 2048)
    for offset in range(0, size, len(block)):
        stream.write(block[:size - offset])


def make_zip(path, count, size):
    with zipfile.ZipFile(path, "w") as archive:
        for index in range(count):
            with archive.open(f"f{index:06}", "w") as member:
                if size:
                    write_payload(member, size)


def make_tar(path, count, size):
    # Stream USTAR directly so tarfile need not retain a million TarInfo objects.
    with path.open("wb") as stream:
        for index in range(count):
            member = tarfile.TarInfo(f"f{index:06}")
            member.size = size
            stream.write(member.tobuf(tarfile.USTAR_FORMAT))
            if size:
                write_payload(stream, size)
                stream.write(bytes(-size % 512))
        stream.write(bytes(1024))


def cases(root, runs):
    yield benchmark(None, "baseline", 0, 0, "baseline", runs)
    for case, count, size in (
        ("small", 1, 1024),
        ("medium", 1, 128 * MIB),
        ("large", 1, 2047 * MIB),
        ("many", 100_000, 0),
        ("near-policy", 999_999, 0),
    ):
        # Classic ZIP stops before the ZIP64 count sentinel. Each flat TAR
        # name consumes one of the 100,000 distinct path nodes.
        zip_count = 65_534 if case == "many" else count
        path = root / "sample.zip"
        make_zip(path, zip_count, size)
        expected = "INVALID_INPUT" if case == "near-policy" else "pass"
        yield benchmark(path, case, zip_count, size, expected, runs)
        path = path.rename(root / "sample.whl")
        yield benchmark(path, case, zip_count, size, expected, runs)
        path.unlink()

        plain = root / "sample.tar"
        make_tar(plain, count, size)
        expected = "PARSER_BUDGET" if case == "near-policy" else "pass"
        yield benchmark(plain, case, count, size, expected, runs)
        for suffix, opener, options in (
            ("gz", gzip.open, {"compresslevel": 1}),
            ("bz2", bz2.open, {"compresslevel": 1}),
            ("xz", lzma.open, {"preset": 0}),
        ):
            path = root / f"sample.tar.{suffix}"
            with plain.open("rb") as source, opener(path, "wb", **options) as target:
                shutil.copyfileobj(source, target, MIB)
            outcome = expected if suffix == "gz" else "R007"
            yield benchmark(path, case, count, size, outcome, runs)
            path.unlink()
        plain.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=3, help="fresh processes per case (default 3)")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    with tempfile.TemporaryDirectory(dir=ROOT) as directory:
        for row in cases(Path(directory), args.runs):
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
