"""Unit tests for skills/clear-writing/scripts/slop_check.py."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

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

    def test_certainly_opener_and_contracted_hedge_detected(self) -> None:
        text = "Certainly! It's worth noting that the cache hit rate doubled.\n"
        report = sc.analyze_text(text)
        categories = {f.category for f in report.findings}
        self.assertIn("filler_opener", categories)
        self.assertIn("empty_hedge", categories)

    def test_technical_terms_avoid_false_positives_while_slop_phrases_flag(self) -> None:
        technical = (
            "Configure the Kerberos realm with a leading underscore and BLE beacon "
            "for robust retry handling.\n"
        )
        tech_report = sc.analyze_text(technical)
        self.assertEqual(tech_report.findings, ())
        self.assertEqual(tech_report.grade, sc.ClarityGrade.CLEAN)

        sloppy = (
            "In the realm of modern tooling, this underscores the importance of "
            "building a beacon of clarity.\n"
        )
        slop_report = sc.analyze_text(sloppy)
        cliches = [f.matched.lower() for f in slop_report.findings if f.category == "ai_cliche"]
        self.assertEqual(len(cliches), 3)

    def test_tilde_fenced_code_blocks_ignored(self) -> None:
        text = (
            "Normal lead sentence.\n\n"
            "~~~python\n"
            "# delve tapestry paradigm shift\n"
            "print('Great question!')\n"
            "~~~\n"
        )
        report = sc.analyze_text(text)
        self.assertEqual(report.findings, ())

    def test_ignore_rule_and_ignore_term_via_api_and_cli(self) -> None:
        monotonous = " ".join(
            [
                "The team shipped the billing update today.",
                "The users tested the checkout screen today.",
                "The leads checked the metrics report today.",
                "The group closed the backlog tickets today.",
                "The staff logged the release summary today.",
                "The squad shared the morning update today.",
            ]
        )
        text = (
            f"{monotonous}\n"
            "Apache Tapestry excels at fostering clean page components.\n"
        )
        default_report = sc.analyze_text(text)
        default_cats = {f.category for f in default_report.findings}
        self.assertIn("monotonous_rhythm", default_cats)
        self.assertIn("ai_cliche", default_cats)

        tuned = sc.analyze_text(
            text,
            ignore_rules=["monotonous_rhythm"],
            ignore_terms=["tapestry", "foster"],
        )
        self.assertEqual(tuned.findings, ())
        self.assertEqual(tuned.grade, sc.ClarityGrade.CLEAN)

        with tempfile.TemporaryDirectory() as tmp:
            draft = Path(tmp) / "draft.md"
            draft.write_text(text, encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = sc.main(
                    [
                        str(draft),
                        "--ignore-rule",
                        "monotonous_rhythm",
                        "--ignore-term",
                        "tapestry",
                        "--ignore-term",
                        "foster",
                        "--json",
                    ]
                )
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["findings"], [])
            self.assertEqual(payload["grade"], "clean")

    def test_inline_suppression_markdown_and_plain_text(self) -> None:
        text = (
            "Great question! <!-- slop-check: ignore -->\n"
            "Let us delve into Apache Tapestry. # slop-check: ignore\n"
            "This paradigm shift works seamlessly.\n"
        )
        report = sc.analyze_text(text)
        self.assertEqual({f.line for f in report.findings}, {3})
        self.assertEqual(report.word_count, 5)
        self.assertEqual(report.sentence_count, 1)

    def test_empty_whitespace_bom_and_non_utf8_edge_cases(self) -> None:
        for empty in ("", "   \n\t  "):
            report = sc.analyze_text(empty)
            self.assertEqual(report.word_count, 0)
            self.assertEqual(report.grade, sc.ClarityGrade.CLEAN)
            self.assertEqual(report.findings, ())

        bom_code = "\ufeff```python\ndelve = 'Great question!'\n```\n"
        self.assertEqual(sc.analyze_text(bom_code).findings, ())

        with tempfile.TemporaryDirectory() as tmp:
            raw_file = Path(tmp) / "latin1.txt"
            raw_file.write_bytes(b"\xef\xbb\xbfRelease notes \xff\xfe ready for review.\n")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = sc.main([str(raw_file), "--json"])
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["grade"], "clean")

    def test_ignore_term_handles_silent_e_inflections_and_punctuation(self) -> None:
        text = "Certainly! We are delving into this without underscoring the importance of speed.\n"
        report = sc.analyze_text(
            text,
            ignore_terms=("certainly!", "delve", "underscore"),
        )
        self.assertEqual(report.findings, ())
        self.assertEqual(report.grade, sc.ClarityGrade.CLEAN)

    def test_filler_opener_variants_match_independently(self) -> None:
        samples = (
            "Great question! Here is the answer.",
            "I'd be happy to review the proposal.",
            "Certainly! Let us update the schedule.",
            "In today's fast-paced world, clarity matters.",
        )
        for sample in samples:
            report = sc.analyze_text(sample)
            categories = {f.category for f in report.findings}
            self.assertIn("filler_opener", categories, msg=f"Missed sample: {sample!r}")

    def test_double_backtick_inline_code_stripped(self) -> None:
        text = "Wrap literal ticks like `` `Great question!` and pivotal `` inside double backticks.\n"
        report = sc.analyze_text(text)
        self.assertEqual(report.findings, ())
        self.assertEqual(report.grade, sc.ClarityGrade.CLEAN)

    def test_unpunctuated_dramatic_negation_and_stdin_non_utf8(self) -> None:
        text = "It's not just speed but reliability that matters here.\n"
        report = sc.analyze_text(text)
        self.assertIn("dramatic_negation", {f.category for f in report.findings})

        raw_stdin = io.TextIOWrapper(
            io.BytesIO(b"\xef\xbb\xbfRelease notes \xff\xfe ready for review.\n"),
            encoding="utf-8",
        )
        buf = io.StringIO()
        with mock.patch.object(sys, "stdin", raw_stdin), redirect_stdout(buf):
            rc = sc.main(["-", "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(buf.getvalue())["grade"], "clean")

        mock_buf = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO("Clean summary.\n")), redirect_stdout(mock_buf):
            rc2 = sc.main(["-", "--json"])
        self.assertEqual(rc2, 0)
        self.assertEqual(json.loads(mock_buf.getvalue())["grade"], "clean")


if __name__ == "__main__":
    unittest.main()
