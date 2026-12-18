"""Unit tests for skills/clear-writing/scripts/slop_check.py."""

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
    / "clear-writing"
    / "scripts"
)
sys.path.insert(0, str(SCRIPTS_DIR))

import slop_check as sc  # noqa: E402


class TestSlopChecker(unittest.TestCase):
    def test_clean_direct_prose_scores_clean(self) -> None:
        text = (
            "Q4 onboarding took four hours after we removed three manual handoffs.\n"
            "IT now provisions laptops on day one. HR owns the checklist.\n"
            "Next step: review the updated template with legal on Thursday.\n"
        )
        report = sc.analyze_text(text)
        self.assertEqual(report.grade, sc.ClarityGrade.CLEAN)
        self.assertEqual(report.clarity_score, 100)
        self.assertEqual(report.findings, ())

    def test_flags_filler_cliches_negation_and_closer(self) -> None:
        text = (
            "Great question! In today's fast-paced landscape, it is important to note that "
            "this pivotal approach isn't just an update — it's a game-changer that fosters "
            "a vibrant tapestry of results. I hope this helps!"
        )
        report = sc.analyze_text(text)
        categories = {f.category for f in report.findings}
        self.assertIn("filler_opener", categories)
        self.assertIn("empty_hedge", categories)
        self.assertIn("ai_cliche", categories)
        self.assertIn("dramatic_negation", categories)
        self.assertIn("sycophantic_closer", categories)
        self.assertEqual(report.grade, sc.ClarityGrade.HEAVY_SLOP)

    def test_ignores_code_blocks_and_inline_cli_flags(self) -> None:
        text = (
            "Run the installer with `--target claude-code --skills all --dry-run` "
            "or pass `--json` and `--protect` on the command line.\n\n"
            "```python\n"
            "# pivotal delve tapestry seamlessly\n"
            "def delve():\n"
            "    return 'Great question!'\n"
            "```\n"
        )
        report = sc.analyze_text(text)
        self.assertEqual(report.findings, ())
        self.assertEqual(report.em_dash_per_100_words, 0.0)
        self.assertEqual(report.grade, sc.ClarityGrade.CLEAN)

    def test_flags_monotonous_sentence_rhythm(self) -> None:
        text = " ".join(
            [
                "The team shipped the billing update today.",
                "The users tested the checkout screen today.",
                "The leads checked the metrics report today.",
                "The group closed the backlog tickets today.",
                "The staff logged the release summary today.",
                "The squad shared the morning update today.",
            ]
        )
        report = sc.analyze_text(text)
        categories = {f.category for f in report.findings}
        self.assertIn("monotonous_rhythm", categories)

    def test_cli_json_and_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            draft = Path(tmp) / "memo.md"
            draft.write_text("Shipping starts Tuesday at 9am.\n", encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = sc.main([str(draft), "--json"])
            self.assertEqual(rc, 0)
            data = json.loads(buf.getvalue())
            self.assertEqual(data["grade"], "clean")

            missing_rc = sc.main([str(Path(tmp) / "nope.md")])
            self.assertEqual(missing_rc, 2)


if __name__ == "__main__":
    unittest.main()
