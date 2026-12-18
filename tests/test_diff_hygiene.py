"""Unit tests for skills/clean-engineering/scripts/diff_hygiene.py."""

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

    def test_multiline_silent_exception_swallow_and_non_swallows(self) -> None:
        swallow_diff = (
            "--- a/worker.py\n"
            "+++ b/worker.py\n"
            "@@ -1,1 +1,14 @@\n"
            "+def run():\n"
            "+    try:\n"
            "+        work()\n"
            "+    except Exception:\n"
            "+        pass\n"
            "+    try:\n"
            "+        work2()\n"
            "+    except Exception as exc:\n"
            "+        # ignore for now\n"
            "+        ...\n"
            "+    try:\n"
            "+        work3()\n"
            "+    except Exception as err: pass\n"
        )
        report = dh.analyze_diff(swallow_diff)
        swallows = [f for f in report.findings if f.category == "silent_exception_swallow"]
        self.assertEqual(len(swallows), 3)

        safe_diff = (
            "--- a/safe.py\n"
            "+++ b/safe.py\n"
            "@@ -1,1 +1,15 @@\n"
            "+def run():\n"
            "+    try:\n"
            "+        parse()\n"
            "+    except ValueError:\n"
            "+        log_error()\n"
            "+        pass\n"
            "+    try:\n"
            "+        call()\n"
            "+    except Exception as exc:\n"
            "+        logger.error(exc)\n"
            "+        raise\n"
            "+    try:\n"
            "+        lookup()\n"
            "+    except KeyError:\n"
            "+        pass\n"
        )
        safe_report = dh.analyze_diff(safe_diff)
        self.assertEqual(safe_report.findings, ())

    def test_debug_leftover_ignores_comments_and_strings_but_catches_real_calls(self) -> None:
        diff = (
            "--- a/service.py\n"
            "+++ b/service.py\n"
            "@@ -1,1 +1,9 @@\n"
            "+# Avoid breakpoint() and pdb.set_trace() in production\n"
            "+// Do not commit console.log() or debugger;\n"
            '+\"\"\"Never leave breakpoint() in handlers.\"\"\"\n'
            '+msg = "strip console.log( calls before merge"\n'
            "+# TODO: remove old console.log() helper\n"
            '+console.log("actual debug output")\n'
            "+debugger\n"
        )
        report = dh.analyze_diff(diff)
        debug_lines = [f.line for f in report.findings if f.category == "debug_leftover"]
        todo_lines = [f.line for f in report.findings if f.category == "unresolved_marker"]
        self.assertEqual(debug_lines, [6, 7])
        self.assertEqual(todo_lines, [5])

    def test_inline_suppression_silences_warnings_but_never_secrets(self) -> None:
        fake_key = "AKIA" + "0123456789ABCDEF"
        diff = (
            "--- a/app.py\n"
            "+++ b/app.py\n"
            "@@ -1,1 +1,8 @@\n"
            "+breakpoint()  # diff-hygiene: ignore\n"
            "+console.log('ok')  // diff-hygiene: ignore\n"
            "+# TODO: tracked in JIRA-123  # diff-hygiene: ignore\n"
            "+try:\n"
            "+    run()\n"
            "+except Exception:  # diff-hygiene: ignore\n"
            "+    pass\n"
            f"+API_KEY = '{fake_key}'  # diff-hygiene: ignore\n"
        )
        report = dh.analyze_diff(diff)
        self.assertFalse(report.passed)
        self.assertEqual([f.category for f in report.findings], ["possible_secret"])

    def test_cli_ignore_rule_and_threshold_flags(self) -> None:
        diff = (
            "--- a/f1.py\n+++ b/f1.py\n@@ -1,0 +1,2 @@\n+# TODO: finish\n+a = 1\n"
            "--- a/f2.py\n+++ b/f2.py\n@@ -1,0 +1,2 @@\n+b = 2\n+c = 3\n"
            "--- a/f3.py\n+++ b/f3.py\n@@ -1,0 +1,2 @@\n+d = 4\n+e = 5\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            diff_file = Path(tmp) / "multi.diff"
            diff_file.write_text(diff, encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = dh.main(
                    [
                        str(diff_file),
                        "--ignore-rule",
                        "unresolved_marker",
                        "--max-added-lines",
                        "4",
                        "--max-files",
                        "2",
                        "--json",
                    ]
                )
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            categories = {f["category"] for f in payload["findings"]}
            self.assertNotIn("unresolved_marker", categories)
            self.assertIn("oversized_diff", categories)
            self.assertIn("wide_blast_radius", categories)

    def test_deleted_files_and_binary_diffs_counted_and_protected(self) -> None:
        diff = (
            "diff --git a/migrations/0001_init.sql b/migrations/0001_init.sql\n"
            "deleted file mode 100644\n"
            "--- a/migrations/0001_init.sql\n"
            "+++ /dev/null\n"
            "@@ -1,2 +0,0 @@\n"
            "-CREATE TABLE users (id INT);\n"
            "diff --git a/assets/logo.png b/assets/logo.png\n"
            "Binary files a/assets/logo.png and b/assets/logo.png differ\n"
            "diff --git a/secrets/cert.pem b/secrets/cert.pem\n"
            "Binary files a/secrets/cert.pem and /dev/null differ\n"
        )
        report = dh.analyze_diff(
            diff,
            protected_patterns=["migrations/*", "assets/*", "secrets/*"],
        )
        self.assertFalse(report.passed)
        self.assertEqual(report.files_changed, 3)
        self.assertEqual(report.lines_removed, 1)
        protected_files = {
            f.file for f in report.findings if f.category == "protected_file"
        }
        self.assertEqual(
            protected_files,
            {"migrations/0001_init.sql", "assets/logo.png", "secrets/cert.pem"},
        )

    def test_edge_cases_empty_crlf_bom_triple_plus_and_non_utf8(self) -> None:
        empty_report = dh.analyze_diff("")
        self.assertTrue(empty_report.passed)
        self.assertEqual(empty_report.files_changed, 0)
        self.assertEqual(empty_report.lines_added, 0)

        crlf_diff = (
            "\ufeff--- a/counter.js\r\n"
            "+++ b/counter.js\r\n"
            "@@ -1,1 +1,4 @@\r\n"
            "----\r\n"
            "+++count;\r\n"
            "+except Exception:\r\n"
            "+    pass\r\n"
        )
        crlf_report = dh.analyze_diff(crlf_diff)
        self.assertEqual(crlf_report.files_changed, 1)
        self.assertEqual(crlf_report.lines_added, 3)
        self.assertEqual(crlf_report.lines_removed, 1)
        self.assertIn(
            "silent_exception_swallow",
            {f.category for f in crlf_report.findings},
        )

        with tempfile.TemporaryDirectory() as tmp:
            raw_diff = Path(tmp) / "raw.diff"
            raw_diff.write_bytes(
                b"--- a/notes.txt\n+++ b/notes.txt\n@@ -1,0 +1,1 @@\n+hello \xff\xfe world\n"
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = dh.main([str(raw_diff), "--json"])
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["lines_added"], 1)

    def test_trailing_whitespace_pass_and_hunk_content_starting_with_triple_dashes(self) -> None:
        diff = (
            "--- a/query.py\n"
            "+++ b/query.py\n"
            "@@ -1,1 +1,5 @@\n"
            "--- old sql comment\n"
            "+++ added_expr\n"
            "+try:\n"
            "+    work()\n"
            "+except Exception:\n"
            "+    pass   \n"
        )
        report = dh.analyze_diff(diff)
        self.assertEqual(report.files_changed, 1)
        self.assertEqual(report.lines_removed, 1)
        self.assertEqual(report.lines_added, 5)
        self.assertEqual(
            [f.category for f in report.findings],
            ["silent_exception_swallow"],
        )

    def test_detects_hyphenated_sk_keys_and_handles_non_utf8_stdin(self) -> None:
        fake_ant = "sk-ant-" + "api03-abcdefghijklmnopqrstuv"
        fake_proj = "sk-proj-" + "1234567890abcdefghijklmno"
        diff = (
            "--- a/config.py\n"
            "+++ b/config.py\n"
            "@@ -1,0 +1,2 @@\n"
            f"+ANTHROPIC_KEY = '{fake_ant}'\n"
            f"+OPENAI_KEY = '{fake_proj}'\n"
        )
        report = dh.analyze_diff(diff)
        self.assertFalse(report.passed)
        secrets = [f for f in report.findings if f.category == "possible_secret"]
        self.assertEqual(len(secrets), 2)

        raw_stdin = io.TextIOWrapper(
            io.BytesIO(
                b"\xef\xbb\xbf--- a/notes.txt\n+++ b/notes.txt\n@@ -1,0 +1,1 @@\n+hi \xff\xfe\n"
            ),
            encoding="utf-8",
        )
        buf = io.StringIO()
        with mock.patch.object(sys, "stdin", raw_stdin), redirect_stdout(buf):
            rc = dh.main(["-", "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(buf.getvalue())["lines_added"], 1)

        mock_buf = io.StringIO()
        with mock.patch.object(
            sys,
            "stdin",
            io.StringIO("--- a/a.py\n+++ b/a.py\n@@ -1,0 +1,1 @@\n+x = 1\n"),
        ), redirect_stdout(mock_buf):
            rc2 = dh.main(["-", "--json"])
        self.assertEqual(rc2, 0)
        self.assertTrue(json.loads(mock_buf.getvalue())["passed"])


if __name__ == "__main__":
    unittest.main()
