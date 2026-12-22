"""Exercise the real process counter and CLI without building large fixtures."""

import runpy
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TOOL = runpy.run_path(str(ROOT / "tools/measure_memory.py"))


class MemoryTests(unittest.TestCase):
    def test_baseline_and_small_archives(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            rows = TOOL["cases"](Path(directory), 1)
            baseline = next(rows)
            archive = next(rows)
            rows.close()
            self.assertEqual(baseline["outcome"], "baseline")
            self.assertEqual(archive["file"], "sample.zip")
            self.assertEqual(archive["outcome"], "pass")
            self.assertGreater(archive["input_bytes"], archive["payload_bytes"])
            for row in (baseline, archive):
                for unit, samples in (("bytes", "peak_bytes"), ("seconds", "seconds")):
                    value, = row[samples]
                    self.assertGreater(value, 0)
                    self.assertEqual(row["median_" + unit], value)
                    self.assertEqual(row["max_" + unit], value)
