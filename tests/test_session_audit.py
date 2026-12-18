"""Unit tests for skills/session-hygiene/scripts/session_audit.py."""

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
        self.assertEqual(sa.parse_transcript('{\n  "messages": []\n}\n'), [])
        self.assertEqual(sa.parse_transcript('{\n  "conversation": []\n}\n'), [])
        self.assertEqual(sa.parse_transcript('{\n  "items": []\n}\n'), [])

    def test_parses_mixed_valid_and_malformed_jsonl_without_swallowing_plain_numbers(self) -> None:
        mixed_jsonl = "\n".join(
            [
                json.dumps({"role": "user", "content": "First valid turn"}),
                '{"role": "assistant", "content": "truncated line',
                json.dumps({"role": "assistant", "content": "Recovered turn"}),
            ]
        )
        messages = sa.parse_transcript(mixed_jsonl)
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0].content, "First valid turn")
        self.assertEqual(messages[1].content, "Recovered turn")

        numeric_plain_text = "42\n\nPlain text note\n\n100\n"
        plain_messages = sa.parse_transcript(numeric_plain_text)
        self.assertEqual(len(plain_messages), 3)

    def test_parses_bom_and_nested_or_non_string_content_blocks(self) -> None:
        bom_json = "\ufeff" + json.dumps(
            [
                {
                    "role": "user",
                    "content": [
                        {"type": "image", "data": 12345},
                        {
                            "type": "tool_result",
                            "content": [{"type": "text", "text": "Nested tool text"}],
                        },
                    ],
                },
                {"role": "model", "parts": [{"text": "Gemini parts reply"}]},
                {"role": 999, "content": {"text": {"value": "Assistants value reply"}}},
                {"role": "user", "content": 42},
                {"role": "assistant", "content": None},
            ]
        )
        messages = sa.parse_transcript(bom_json)
        self.assertEqual(len(messages), 3)
        self.assertEqual(messages[0], sa.Message(role="user", content="Nested tool text"))
        self.assertEqual(messages[1], sa.Message(role="assistant", content="Gemini parts reply"))
        self.assertEqual(messages[2], sa.Message(role="unknown", content="Assistants value reply"))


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
        codex_report = sa.evaluate_session(metrics, platform=sa.Platform.CODEX)
        chatgpt_report = sa.evaluate_session(metrics, platform=sa.Platform.CHATGPT)
        web_report = sa.evaluate_session(metrics, platform=sa.Platform.CLAUDE)

        self.assertEqual(hermes_report.status, sa.HealthStatus.YELLOW)
        self.assertEqual(hermes_report.primary_action, sa.ActionKind.COMPACT)
        self.assertIn("/compress", hermes_report.command_hint)
        self.assertIn("/compact", cc_report.command_hint)
        self.assertIn("/compact", codex_report.command_hint)
        self.assertIn("Briefcase Handoff", chatgpt_report.command_hint)
        self.assertIn("Briefcase Handoff", web_report.command_hint)

        red_metrics = sa.extract_metrics(
            [
                sa.Message("user", "Always use concise tables."),
                sa.Message("user", "Unrelated question: plan my weekend trip."),
            ]
        )
        codex_red = sa.evaluate_session(red_metrics, platform=sa.Platform.CODEX)
        chatgpt_red = sa.evaluate_session(red_metrics, platform=sa.Platform.CHATGPT)
        self.assertIn("AGENTS.md", codex_red.command_hint)
        self.assertIn("/new", codex_red.command_hint)
        self.assertIn("Saved Memory", chatgpt_red.command_hint)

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

    def test_large_paste_count_ignores_long_assistant_responses(self) -> None:
        long_block = "x" * 3_500
        assistant_only = [
            sa.Message("user", "Write the full parser module."),
            sa.Message("assistant", long_block),
        ]
        self.assertEqual(sa.extract_metrics(assistant_only).large_paste_count, 0)

        with_user_paste = [
            sa.Message("user", long_block),
            sa.Message("assistant", long_block),
        ]
        self.assertEqual(sa.extract_metrics(with_user_paste).large_paste_count, 1)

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

    def test_empty_and_single_turn_transcripts_are_green(self) -> None:
        empty_report = sa.evaluate_session(sa.extract_metrics([]))
        self.assertEqual(empty_report.status, sa.HealthStatus.GREEN)
        self.assertEqual(empty_report.primary_action, sa.ActionKind.KEEP_GOING)
        self.assertIn("No messages", empty_report.reasons[0])

        single_report = sa.evaluate_session(
            sa.extract_metrics([sa.Message("user", "Quick sanity check.")])
        )
        self.assertEqual(single_report.status, sa.HealthStatus.GREEN)
        self.assertEqual(single_report.metrics.turn_count, 1)

    def test_pattern_false_positive_guards_and_real_signals(self) -> None:
        benign_messages = [
            sa.Message("user", "Don't touch unrelated files in this PR."),
            sa.Message("user", "Put auth in a completely separate module."),
            sa.Message("user", "POST /tasks creates a new task in Postgres."),
            sa.Message("user", "Change the subject of this email to Q4 Update."),
            sa.Message("user", "Show 'Try again later' on 429 rate-limit errors."),
            sa.Message("user", "Add a 'Start over' reset button to the wizard."),
            sa.Message("user", "Every time I click save, the form crashes."),
        ]
        benign_metrics = sa.extract_metrics(benign_messages)
        self.assertEqual(benign_metrics.explicit_topic_shifts, 0)
        self.assertEqual(benign_metrics.correction_loops, 0)
        self.assertEqual(benign_metrics.reusable_rule_signals, 0)

        real_messages = [
            sa.Message("user", "Every time you write SQL, use parameterized queries."),
            sa.Message("user", "Try again with shorter bullets."),
            sa.Message("user", "Let's start over."),
            sa.Message("user", "New task: draft my cover letter."),
        ]
        real_metrics = sa.extract_metrics(real_messages)
        self.assertEqual(real_metrics.reusable_rule_signals, 1)
        self.assertEqual(real_metrics.correction_loops, 2)
        self.assertEqual(real_metrics.explicit_topic_shifts, 1)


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

    def test_cli_handles_bom_and_non_utf8_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw_file = Path(tmp) / "raw.jsonl"
            raw_file.write_bytes(
                b'\xef\xbb\xbf{"role": "user", "content": "Hello \xff\xfe world"}\n'
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = sa.main([str(raw_file), "--json"])
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["metrics"]["turn_count"], 1)
            self.assertEqual(payload["status"], "green")

    def test_cli_stdin_handles_malformed_utf8_and_stringio_mock(self) -> None:
        raw_stdin = io.TextIOWrapper(
            io.BytesIO(b"\xef\xbb\xbfUser: Hello \xff\xfe world\nAssistant: Hi!\n"),
            encoding="utf-8",
        )
        buf = io.StringIO()
        with mock.patch.object(sys, "stdin", raw_stdin), redirect_stdout(buf):
            rc = sa.main(["-", "--json"])
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["metrics"]["turn_count"], 2)
        self.assertEqual(payload["status"], "green")

        mock_buf = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO("User: Quick check.\n")), redirect_stdout(mock_buf):
            rc2 = sa.main(["-", "--json"])
        self.assertEqual(rc2, 0)
        self.assertEqual(json.loads(mock_buf.getvalue())["metrics"]["turn_count"], 1)


if __name__ == "__main__":
    unittest.main()
