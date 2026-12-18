"""Unit tests for skills/clean-engineering/scripts/diff_hygiene.py."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

SCRIPTS_DIR = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "clean-engineering"
    / "scripts"
)
sys.path.insert(0, str(SCRIPTS_DIR))

import diff_hygiene as dh  # noqa: E402


class TestDiffHygiene(unittest.TestCase):
    def test_clean_small_diff_passes(self) -> None:
        diff = (
            "--- a/src/math_utils.py\n"
            "+++ b/src/math_utils.py\n"
            "@@ -1,2 +1,4 @@\n"
            " def add(a: int, b: int) -> int:\n"
            "-    return a + b\n"
            "+    if a < 0 or b < 0:\n"
            "+        raise ValueError('inputs must be non-negative')\n"
            "+    return a + b\n"
        )
        report = dh.analyze_diff(diff)
        self.assertTrue(report.passed)
        self.assertEqual(report.files_changed, 1)
        self.assertEqual(report.lines_added, 3)
        self.assertEqual(report.lines_removed, 1)
        self.assertEqual(report.findings, ())

    def test_detects_silent_swallow_debug_and_todo(self) -> None:
        diff = (
            "--- a/app.py\n"
            "+++ b/app.py\n"
            "@@ -10,2 +10,6 @@\n"
            "+    breakpoint()\n"
            "+    # TODO: clean this up later\n"
            "+    try:\n"
            "+        run()\n"
            "+    except Exception: pass\n"
        )
        report = dh.analyze_diff(diff)
        self.assertTrue(report.passed)  # warnings/info do not hard-block
        categories = {f.category for f in report.findings}
        self.assertIn("debug_leftover", categories)
        self.assertIn("unresolved_marker", categories)
        self.assertIn("silent_exception_swallow", categories)

    def test_blocks_protected_file_and_secret_signature(self) -> None:
        fake_key = "AKIA" + "0123456789ABCDEF"
        diff = (
            "--- a/migrations/0001_init.sql\n"
            "+++ b/migrations/0001_init.sql\n"
            "@@ -1,1 +1,2 @@\n"
            f"+-- key={fake_key}\n"
        )
        report = dh.analyze_diff(diff, protected_patterns=["migrations/*"])
        self.assertFalse(report.passed)
        categories = {f.category for f in report.findings}
        self.assertIn("protected_file", categories)
        self.assertIn("possible_secret", categories)

    def test_flags_oversized_diff(self) -> None:
        added_lines = "\n".join(f"+x_{i} = {i}" for i in range(420))
        diff = f"--- a/big.py\n+++ b/big.py\n@@ -1,0 +1,420 @@\n{added_lines}\n"
        report = dh.analyze_diff(diff)
        categories = {f.category for f in report.findings}
        self.assertIn("oversized_diff", categories)

    def test_cli_returns_nonzero_on_blocker(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            diff_file = Path(tmp) / "change.diff"
            diff_file.write_text(
                "--- a/prod.env\n+++ b/prod.env\n@@ -1,1 +1,2 @@\n+FOO=bar\n",
                encoding="utf-8",
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = dh.main([str(diff_file), "--protect", "prod.env", "--json"])
            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertFalse(payload["passed"])


if __name__ == "__main__":
    unittest.main()
