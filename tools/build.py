"""Check generated inputs and build the ArchiveProof skill bundle."""

import argparse
import hashlib
import io
import runpy
import shutil
import stat
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = Path("skills/archiveproof")
BUNDLE = "archiveproof-skill.zip"
FIXED_TIME = (1980, 1, 1, 0, 0, 0)
MAX_SOURCE_BYTES = 1_048_576
DEMO_FILES = {
    "assets/demo/sample-baseline.zip": 0o644,
    "assets/demo/sample-flagged.zip": 0o666,
}
SKILL_FILES = (
    "SKILL.md",
    "agents/openai.yaml",
    *DEMO_FILES,
    "references/input-format.md",
    "references/limits.md",
    "references/rules.md",
    "docs/schema.json",
    "scripts/archiveproof.py",
)
DEMO_PAYLOAD = b"The paper moon is made of cardboard.\n"


def checked_path(root, relative):
    """Reject links and special files along a fixed repository-relative path."""
    path = root
    components = Path(relative).parts
    for index, component in enumerate(components):
        path /= component
        info = path.lstat()
        is_file = index == len(components) - 1
        expected = stat.S_ISREG if is_file else stat.S_ISDIR
        attributes = getattr(info, "st_file_attributes", 0)
        if not expected(info.st_mode) or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise OSError(f"unexpected file type: {relative}")
        if is_file and info.st_nlink != 1:
            raise OSError(f"unexpected link count: {relative}")
    return path


def zip_bytes(entries):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data, mode in sorted(entries):
            info = zipfile.ZipInfo(name, FIXED_TIME)
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | mode) << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_STORED)
    return buffer.getvalue()


def read_skill(root):
    files = {}
    for name, mode in DEMO_FILES.items():
        expected = zip_bytes([("sample.txt", DEMO_PAYLOAD, mode)])
        with checked_path(root, SKILL / name).open("rb") as fixture:
            actual = fixture.read(len(expected) + 1)
        if actual != expected:
            raise ValueError(f"fixture drift: {name}")
        files[name] = actual
    for name in SKILL_FILES:
        if name not in files:
            with checked_path(root, SKILL / name).open("rb") as source:
                data = source.read(MAX_SOURCE_BYTES + 1)
            if len(data) > MAX_SOURCE_BYTES:
                raise ValueError(f"source too large: {name}")
            files[name] = data
    return files


def check_facts(root):
    # Reuse the same manifest, rule reference and schema assertions as CI.
    # The skill sources are already bounded by read_skill in this trusted checkout.
    test_module = "tests/test_facts.py"
    for name in ("product.json", "SECURITY.md", test_module):
        path = checked_path(root, name)
        if path.stat().st_size > MAX_SOURCE_BYTES:
            raise ValueError(f"source too large: {name}")
    try:
        tests = runpy.run_path(str(root / test_module))
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(tests["ContractFacts"])
        result = unittest.TestResult()
        result.failfast = True
        suite.run(result)
    except Exception:
        # Includes SyntaxError raised while compiling the fact-test module.
        raise ValueError("fact tests failed to run") from None
    if result.errors:
        raise ValueError("fact tests failed to run")
    if result.failures:
        test, _ = result.failures[0]
        raise ValueError(f"fact check failed: {test.id()}")
    return result.wasSuccessful()


def write_dist(root, files):
    payload = zip_bytes(
        (f"archiveproof/{name}", files[name], 0o644) for name in SKILL_FILES
    )
    checksum = f"{hashlib.sha256(payload).hexdigest()}  {BUNDLE}\n".encode("ascii")
    dist = root / "dist"
    dist.mkdir(exist_ok=True)
    info = dist.lstat()
    attributes = getattr(info, "st_file_attributes", 0)
    if not stat.S_ISDIR(info.st_mode) or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise OSError("unexpected file type: dist")
    bundle = dist / BUNDLE
    with tempfile.TemporaryDirectory(dir=dist) as directory:
        staging = Path(directory)
        (staging / BUNDLE).write_bytes(payload)
        (staging / "SHA256SUMS").write_bytes(checksum)
        backup = staging / "previous.zip"
        try:
            previous = checked_path(dist, BUNDLE)
        except FileNotFoundError:
            previous = None
        if previous is not None:
            shutil.copyfile(previous, backup)
        (staging / BUNDLE).replace(bundle)
        try:
            (staging / "SHA256SUMS").replace(dist / "SHA256SUMS")
        except OSError:
            if previous is None:
                bundle.unlink()
            else:
                backup.replace(bundle)
            raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="check demo fixtures and facts")
    mode.add_argument("--dist", action="store_true", help="check and build the skill ZIP")
    args = parser.parse_args(argv)
    try:
        files = read_skill(ROOT)
        if not check_facts(ROOT):
            return 1
        if args.dist:
            write_dist(ROOT, files)
    except (OSError, ValueError) as error:
        detail = ascii(str(error)[:200])[1:-1]
        print(f"build: {detail}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
