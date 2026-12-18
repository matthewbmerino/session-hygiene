#!/usr/bin/env python3
"""Zero-dependency unified diff hygiene checker.

Inspects a unified git diff (from a file or stdin) for oversized changesets,
debug leftovers, silent exception swallows, hardcoded secret signatures,
newly added TODO/FIXME markers, and touches to protected file patterns.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Sequence


class Severity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    BLOCKER = "blocker"


@dataclass(frozen=True)
class DiffFinding:
    severity: Severity
    category: str
    file: str
    line: int
    detail: str


@dataclass(frozen=True)
class DiffReport:
    passed: bool
    files_changed: int
    lines_added: int
    lines_removed: int
    findings: tuple[DiffFinding, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "files_changed": self.files_changed,
            "lines_added": self.lines_added,
            "lines_removed": self.lines_removed,
            "findings": [
                {**asdict(f), "severity": f.severity.value} for f in self.findings
            ],
        }


MAX_RECOMMENDED_ADDED_LINES = 400
MAX_RECOMMENDED_FILES = 12

_HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_BINARY_DIFF_RE = re.compile(r"^Binary files (.+) and (.+) differ$")
_INLINE_IGNORE_RE = re.compile(
    r"(?:#|//|/\*|--|<!--)\s*diff-hygiene:\s*ignore\b",
    re.IGNORECASE,
)
_BROAD_EXCEPT_HEADER_RE = re.compile(
    r"^\s*except(?:\s+(?:Exception|BaseException)(?:\s+as\s+[A-Za-z_]\w*)?)?\s*:\s*(?:#.*)?$"
)
_PASS_ONLY_RE = re.compile(r"^\s*(?:pass|\.\.\.)\s*(?:#.*)?$")
_SILENT_SWALLOW_DETAIL = (
    "Silent exception swallow detected; log, handle specifically, or re-raise."
)

_ADDED_LINE_RULES: tuple[tuple[Severity, str, re.Pattern[str], str], ...] = (
    (
        Severity.BLOCKER,
        "possible_secret",
        re.compile(
            r"(?:AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)"
        ),
        "Possible hardcoded secret or private key added in diff.",
    ),
    (
        Severity.WARNING,
        "silent_exception_swallow",
        re.compile(
            r"^\s*except(?:\s+(?:Exception|BaseException)(?:\s+as\s+[A-Za-z_]\w*)?)?\s*:\s*(?:pass|\.\.\.)\s*(?:#.*)?$"
        ),
        _SILENT_SWALLOW_DETAIL,
    ),
    (
        Severity.WARNING,
        "bare_except",
        re.compile(r"^\s*except\s*:\s*(?:#.*)?$"),
        "Bare 'except:' catches KeyboardInterrupt/SystemExit; catch specific exceptions.",
    ),
    (
        Severity.WARNING,
        "debug_leftover",
        re.compile(
            r"\b(?:breakpoint\s*\(\)|pdb\.set_trace\s*\(\)|console\.log\s*\(|debugger\s*;)|^\s*debugger\s*$"
        ),
        "Debug statement left in added code.",
    ),
    (
        Severity.INFO,
        "unresolved_marker",
        re.compile(r"\b(?:TODO|FIXME|XXX|HACK)\b"),
        "New TODO/FIXME/HACK marker added—confirm whether it should be resolved before merge.",
    ),
)

ALL_RULES: frozenset[str] = frozenset(
    [rule[1] for rule in _ADDED_LINE_RULES]
    + ["protected_file", "oversized_diff", "wide_blast_radius"]
)


def _normalize_diff_path(raw_path: str) -> str:
    cleaned = raw_path.strip()
    if len(cleaned) >= 2 and cleaned[0] == '"' and cleaned[-1] == '"':
        cleaned = cleaned[1:-1]
    if cleaned.startswith(("a/", "b/")):
        return cleaned[2:]
    return cleaned


def _strip_comments_and_strings(line: str) -> str:
    """Strip comments and single-line quoted literals to reduce debug_leftover false positives."""
    stripped = line.lstrip()
    if (
        not stripped
        or stripped.startswith(("#", "//", "/*", "*/", "-- ", '"""', "'''"))
        or stripped == "*"
        or stripped.startswith(("* ", "*\t"))
    ):
        return ""

    out: list[str] = []
    in_quote: str | None = None
    idx = 0
    length = len(line)
    while idx < length:
        ch = line[idx]
        if in_quote is not None:
            if ch == "\\" and idx + 1 < length:
                idx += 2
                continue
            if ch == in_quote:
                in_quote = None
            idx += 1
            continue

        if ch in ("'", '"', "`"):
            in_quote = ch
            out.append(" ")
            idx += 1
            continue
        if ch == "#":
            break
        if ch == "/" and idx + 1 < length and line[idx + 1] in ("/", "*"):
            break
        out.append(ch)
        idx += 1
    return "".join(out)


def _indent_width(code: str) -> int:
    expanded = code.expandtabs(4)
    return len(expanded) - len(expanded.lstrip(" "))


def _check_protected_path(
    path: str,
    protected_patterns: Sequence[str],
    ignored_rules: set[str],
    checked_paths: set[str],
    findings: list[DiffFinding],
    verb: str = "Modified",
) -> None:
    if "protected_file" in ignored_rules or path in checked_paths:
        return
    checked_paths.add(path)
    for pattern in protected_patterns:
        if fnmatch.fnmatch(path, pattern):
            findings.append(
                DiffFinding(
                    severity=Severity.BLOCKER,
                    category="protected_file",
                    file=path,
                    line=0,
                    detail=f"{verb} protected path matching '{pattern}'.",
                )
            )


def _step_except_tracker(
    pending_except: tuple[int, bool, bool] | None,
    code: str,
    is_added: bool,
    line_suppressed: bool,
    current_file: str,
    current_line: int,
    ignored_rules: set[str],
    findings: list[DiffFinding],
) -> tuple[int, bool, bool] | None:
    """Advance the multi-line broad-except silent-swallow tracker by one new-file line."""
    stripped = code.strip()
    if pending_except is not None:
        exc_indent, exc_added, exc_suppressed = pending_except
        if not stripped or stripped.startswith("#"):
            return pending_except
        if _indent_width(code) > exc_indent:
            if (
                (is_added or exc_added)
                and _PASS_ONLY_RE.match(code)
                and "silent_exception_swallow" not in ignored_rules
                and not (exc_suppressed or line_suppressed)
            ):
                findings.append(
                    DiffFinding(
                        severity=Severity.WARNING,
                        category="silent_exception_swallow",
                        file=current_file,
                        line=current_line,
                        detail=_SILENT_SWALLOW_DETAIL,
                    )
                )
            return None
        pending_except = None

    if _BROAD_EXCEPT_HEADER_RE.match(code):
        return (_indent_width(code), is_added, line_suppressed)
    return None


def analyze_diff(
    diff_text: str,
    protected_patterns: Sequence[str] = (),
    ignore_rules: Sequence[str] = (),
    max_added_lines: int = MAX_RECOMMENDED_ADDED_LINES,
    max_files: int = MAX_RECOMMENDED_FILES,
) -> DiffReport:
    """Analyze a unified diff and return structured hygiene findings."""
    cleaned_diff = diff_text.lstrip("\ufeff")
    ignored_rules = {rule.strip().lower() for rule in ignore_rules if rule.strip()}

    findings: list[DiffFinding] = []
    files_seen: list[str] = []
    protected_checked: set[str] = set()
    current_file = "<unknown>"
    pending_old_file: str | None = None
    # Tracks a broad `except:` / `except Exception:` header awaiting its first body statement:
    # (indent_width, header_was_added, header_was_suppressed)
    pending_except: tuple[int, bool, bool] | None = None
    current_line = 0
    old_remaining = 0
    new_remaining = 0
    lines_added = 0
    lines_removed = 0

    def register_file(path: str, verb: str = "Modified") -> None:
        if path not in files_seen:
            files_seen.append(path)
        _check_protected_path(
            path,
            protected_patterns,
            ignored_rules,
            protected_checked,
            findings,
            verb=verb,
        )

    for raw_line in cleaned_diff.splitlines():
        if raw_line.startswith("diff --git "):
            pending_old_file = None
            pending_except = None
            old_remaining = 0
            new_remaining = 0
            continue

        binary_match = _BINARY_DIFF_RE.match(raw_line)
        if binary_match:
            left_raw, right_raw = binary_match.group(1).strip(), binary_match.group(2).strip()
            if right_raw != "/dev/null":
                current_file = _normalize_diff_path(right_raw)
                register_file(current_file)
                if left_raw != "/dev/null":
                    left_norm = _normalize_diff_path(left_raw)
                    if left_norm != current_file:
                        _check_protected_path(
                            left_norm,
                            protected_patterns,
                            ignored_rules,
                            protected_checked,
                            findings,
                            verb="Modified",
                        )
            elif left_raw != "/dev/null":
                current_file = _normalize_diff_path(left_raw)
                register_file(current_file, verb="Deleted")
            pending_old_file = None
            pending_except = None
            continue

        in_hunk = old_remaining > 0 or new_remaining > 0

        if not in_hunk and raw_line.startswith("--- "):
            old_target = raw_line[4:].split("\t", 1)[0].strip()
            pending_old_file = (
                None if old_target == "/dev/null" else _normalize_diff_path(old_target)
            )
            pending_except = None
            continue

        if not in_hunk and raw_line.startswith("+++ "):
            target = raw_line[4:].split("\t", 1)[0].strip()
            if target != "/dev/null":
                current_file = _normalize_diff_path(target)
                register_file(current_file)
                if pending_old_file and pending_old_file != current_file:
                    _check_protected_path(
                        pending_old_file,
                        protected_patterns,
                        ignored_rules,
                        protected_checked,
                        findings,
                        verb="Renamed",
                    )
            elif pending_old_file:
                current_file = pending_old_file
                register_file(current_file, verb="Deleted")
            else:
                current_file = "<unknown>"
            pending_old_file = None
            pending_except = None
            continue

        hunk = _HUNK_HEADER_RE.match(raw_line)
        if hunk:
            old_remaining = 1 if hunk.group(1) is None else int(hunk.group(1))
            current_line = int(hunk.group(2))
            new_remaining = 1 if hunk.group(3) is None else int(hunk.group(3))
            pending_except = None
            continue

        if raw_line.startswith("\\"):
            continue

        if raw_line.startswith("+"):
            lines_added += 1
            added_code = raw_line[1:]
            line_suppressed = bool(_INLINE_IGNORE_RE.search(added_code))
            code_for_debug = _strip_comments_and_strings(added_code)

            for severity, category, pattern, detail in _ADDED_LINE_RULES:
                if category in ignored_rules:
                    continue
                if line_suppressed and severity != Severity.BLOCKER:
                    continue
                target_text = code_for_debug if category == "debug_leftover" else added_code
                if pattern.search(target_text):
                    findings.append(
                        DiffFinding(
                            severity=severity,
                            category=category,
                            file=current_file,
                            line=current_line,
                            detail=detail,
                        )
                    )

            pending_except = _step_except_tracker(
                pending_except=pending_except,
                code=added_code,
                is_added=True,
                line_suppressed=line_suppressed,
                current_file=current_file,
                current_line=current_line,
                ignored_rules=ignored_rules,
                findings=findings,
            )

            current_line += 1
            new_remaining = max(0, new_remaining - 1)
        elif raw_line.startswith("-"):
            lines_removed += 1
            old_remaining = max(0, old_remaining - 1)
        elif raw_line.startswith(" "):
            ctx_code = raw_line[1:]
            ctx_suppressed = bool(_INLINE_IGNORE_RE.search(ctx_code))
            pending_except = _step_except_tracker(
                pending_except=pending_except,
                code=ctx_code,
                is_added=False,
                line_suppressed=ctx_suppressed,
                current_file=current_file,
                current_line=current_line,
                ignored_rules=ignored_rules,
                findings=findings,
            )

            current_line += 1
            old_remaining = max(0, old_remaining - 1)
            new_remaining = max(0, new_remaining - 1)

    if "oversized_diff" not in ignored_rules and lines_added > max_added_lines:
        findings.append(
            DiffFinding(
                severity=Severity.WARNING,
                category="oversized_diff",
                file="<diff>",
                line=0,
                detail=(
                    f"Diff adds {lines_added} lines (recommended <= {max_added_lines}); "
                    "consider splitting into smaller reviewable commits."
                ),
            )
        )

    if "wide_blast_radius" not in ignored_rules and len(files_seen) > max_files:
        findings.append(
            DiffFinding(
                severity=Severity.WARNING,
                category="wide_blast_radius",
                file="<diff>",
                line=0,
                detail=(
                    f"Diff touches {len(files_seen)} files (recommended <= {max_files}); "
                    "verify scope is tightly bounded."
                ),
            )
        )

    has_blocker = any(f.severity == Severity.BLOCKER for f in findings)
    return DiffReport(
        passed=not has_blocker,
        files_changed=len(files_seen),
        lines_added=lines_added,
        lines_removed=lines_removed,
        findings=tuple(findings),
    )


def format_report(report: DiffReport) -> str:
    verdict = "PASS" if report.passed else "BLOCKED"
    lines = [
        f"Diff Hygiene: {verdict} ({report.files_changed} files, +{report.lines_added}/-{report.lines_removed} lines)",
    ]
    if not report.findings:
        lines.append("No hygiene issues detected.")
        return "\n".join(lines)

    for item in report.findings:
        loc = f"{item.file}:{item.line}" if item.line > 0 else item.file
        lines.append(f"  - [{item.severity.value.upper()}] {item.category} ({loc}): {item.detail}")
    return "\n".join(lines)


def _non_negative_int(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: {raw!r}") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("value must be >= 0")
    return value


def _read_stdin_text() -> str:
    buffer = getattr(sys.stdin, "buffer", None)
    if buffer is not None:
        return buffer.read().decode("utf-8-sig", errors="replace")
    return sys.stdin.read()


def _read_input(source: str) -> tuple[str | None, int]:
    if source == "-":
        try:
            return _read_stdin_text(), 0
        except OSError as exc:
            print(f"Error: could not read stdin: {exc}", file=sys.stderr)
            return None, 2
    path = Path(source)
    if not path.is_file():
        print(f"Error: file not found: {path}", file=sys.stderr)
        return None, 2
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace"), 0
    except OSError as exc:
        print(f"Error: could not read {path}: {exc}", file=sys.stderr)
        return None, 2


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="diff_hygiene.py",
        description="Inspect a unified git diff for scope, debug leftovers, silent swallows, and secrets.",
    )
    parser.add_argument(
        "source",
        help="Path to a unified diff file, or '-' to read from stdin (e.g. git diff | diff_hygiene.py -).",
    )
    parser.add_argument(
        "--protect",
        action="append",
        default=[],
        help="Glob pattern for protected files (repeatable, e.g. --protect 'migrations/*').",
    )
    parser.add_argument(
        "--ignore-rule",
        action="append",
        default=[],
        choices=sorted(ALL_RULES),
        help="Rule category to skip (repeatable, e.g. --ignore-rule unresolved_marker).",
    )
    parser.add_argument(
        "--max-added-lines",
        type=_non_negative_int,
        default=MAX_RECOMMENDED_ADDED_LINES,
        help=f"Maximum recommended added lines before warning (default: {MAX_RECOMMENDED_ADDED_LINES}).",
    )
    parser.add_argument(
        "--max-files",
        type=_non_negative_int,
        default=MAX_RECOMMENDED_FILES,
        help=f"Maximum recommended changed files before warning (default: {MAX_RECOMMENDED_FILES}).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output structured JSON.",
    )
    args = parser.parse_args(argv)

    raw_text, rc = _read_input(args.source)
    if raw_text is None:
        return rc

    report = analyze_diff(
        raw_text,
        protected_patterns=args.protect,
        ignore_rules=args.ignore_rule,
        max_added_lines=args.max_added_lines,
        max_files=args.max_files,
    )
    if args.as_json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(format_report(report))
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
