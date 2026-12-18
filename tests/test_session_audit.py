"""Unit tests for skills/session-hygiene/scripts/session_audit.py."""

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
    / "session-hygiene"
    / "scripts"
)
sys.path.insert(0, str(SCRIPTS_DIR))

import session_audit as sa  # noqa: E402


class TestTranscriptParsing(unittest.TestCase):
    def test_parses_jsonl_with_nested_message(self) -> None:
        raw = "\n".join(
            [
                json.dumps({"message": {"role": "user", "content": "Draft an email"}}),
                json.dumps({"message": {"role": "assistant", "content": "Here is a draft."}}),
            ]
        )
        messages = sa.parse_transcript(raw)
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0], sa.Message(role="user", content="Draft an email"))
        self.assertEqual(messages[1], sa.Message(role="assistant", content="Here is a draft."))

    def test_parses_json_array_with_content_blocks(self) -> None:
        raw = json.dumps(
            [
                {"role": "human", "content": [{"type": "text", "text": "Hello team"}]},
                {"role": "model", "content": "Hi there!"},
            ]
        )
        messages = sa.parse_transcript(raw)
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0].role, "user")
        self.assertEqual(messages[0].content, "Hello team")
        self.assertEqual(messages[1].role, "assistant")

    def test_parses_markdown_chat_log(self) -> None:
        raw = (
            "### User: Summarize the Q3 notes\n"
            "Assistant: Here is a 3-bullet summary.\n"
            "**User:** Thanks, make it shorter.\n"
        )
        messages = sa.parse_transcript(raw)
        self.assertEqual(len(messages), 3)
        self.assertEqual(messages[0].role, "user")
        self.assertEqual(messages[1].role, "assistant")
        self.assertEqual(messages[2].content, "Thanks, make it shorter.")

    def test_handles_empty_input(self) -> None:
        self.assertEqual(sa.parse_transcript("   \n  "), [])


class TestSessionScoring(unittest.TestCase):
    def test_short_clean_chat_is_green(self) -> None:
        messages = [
            sa.Message("user", "Help me outline a 1-page vendor comparison."),
            sa.Message("assistant", "Sure, here are four columns to compare."),
            sa.Message("user", "Looks great, add a pricing row."),
        ]
        metrics = sa.extract_metrics(messages)
        report = sa.evaluate_session(metrics, platform=sa.Platform.CLAUDE)
        self.assertEqual(report.status, sa.HealthStatus.GREEN)
        self.assertEqual(report.primary_action, sa.ActionKind.KEEP_GOING)
        self.assertGreaterEqual(report.health_score, 90)
        self.assertFalse(report.save_rules_first)

    def test_long_same_topic_chat_recommends_compact_per_platform(self) -> None:
        messages = []
        for idx in range(11):
            messages.append(
                sa.Message("user", f"Refine budget spreadsheet milestone {idx} forecast variance.")
            )
            messages.append(
                sa.Message("assistant", "Updated the budget spreadsheet milestone forecast. " * 20)
            )
        metrics = sa.extract_metrics(messages)
        hermes_report = sa.evaluate_session(metrics, platform=sa.Platform.HERMES)
        cc_report = sa.evaluate_session(metrics, platform=sa.Platform.CLAUDE_CODE)
        web_report = sa.evaluate_session(metrics, platform=sa.Platform.CLAUDE)

        self.assertEqual(hermes_report.status, sa.HealthStatus.YELLOW)
        self.assertEqual(hermes_report.primary_action, sa.ActionKind.COMPACT)
        self.assertIn("/compress", hermes_report.command_hint)
        self.assertIn("/compact", cc_report.command_hint)
        self.assertIn("Briefcase Handoff", web_report.command_hint)

    def test_explicit_topic_shift_triggers_red_and_save_rules(self) -> None:
        messages = [
            sa.Message("user", "Always keep executive memos under five bullets."),
            sa.Message("assistant", "Understood."),
            sa.Message("user", "Unrelated question: now let's plan my vacation itinerary."),
        ]
        metrics = sa.extract_metrics(messages)
        report = sa.evaluate_session(metrics, platform=sa.Platform.ANTIGRAVITY)
        self.assertEqual(report.status, sa.HealthStatus.RED)
        self.assertEqual(report.primary_action, sa.ActionKind.START_FRESH)
        self.assertTrue(report.save_rules_first)
        self.assertIn("/learn", report.command_hint)

    def test_repeated_correction_loops_and_large_pastes_degrade_health(self) -> None:
        big_log = "ERROR stack trace line\n" * 200
        messages = [
            sa.Message("user", f"Fix this log:\n{big_log}"),
            sa.Message("assistant", "Try changing line 1."),
            sa.Message("user", "No, I meant the billing sheet. You forgot the header."),
            sa.Message("assistant", "Sorry, trying again."),
            sa.Message("user", f"Still wrong, try again with this dump:\n{big_log}"),
        ]
        metrics = sa.extract_metrics(messages)
        self.assertEqual(metrics.correction_loops, 2)
        self.assertEqual(metrics.large_paste_count, 2)
        report = sa.evaluate_session(metrics, platform=sa.Platform.CLAUDE_CODE)
        self.assertIn(report.status, {sa.HealthStatus.YELLOW, sa.HealthStatus.RED})

    def test_lexical_drift_detected_across_six_divergent_user_turns(self) -> None:
        messages = [
            sa.Message("user", "Quarterly revenue forecast spreadsheet formula reconciliation."),
            sa.Message("user", "Adjust revenue forecast margin projection worksheet."),
            sa.Message("user", "Validate spreadsheet EBITDA quarterly forecast variance."),
            sa.Message("user", "Draft gardening compost watering schedule tomatoes."),
            sa.Message("user", "Compare heirloom tomato fertilizer pruning greenhouse."),
            sa.Message("user", "Troubleshoot aphids basil leaves backyard planter."),
        ]
        metrics = sa.extract_metrics(messages)
        self.assertTrue(metrics.lexical_drift_detected)


class TestCli(unittest.TestCase):
    def test_cli_json_output_and_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            transcript = Path(tmp) / "chat.md"
            transcript.write_text(
                "User: Quick question about PTO dates.\nAssistant: Sure!\n",
                encoding="utf-8",
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = sa.main([str(transcript), "--platform", "hermes", "--json"])
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["platform"], "hermes")
            self.assertEqual(payload["status"], "green")

            missing_rc = sa.main([str(Path(tmp) / "does-not-exist.md")])
            self.assertEqual(missing_rc, 2)


if __name__ == "__main__":
    unittest.main()
