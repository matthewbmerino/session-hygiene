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

_HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")

_ADDED_LINE_RULES: tuple[tuple[Severity, str, re.Pattern[str], str], ...] = (
    (
        Severity.BLOCKER,
        "possible_secret",
        re.compile(
            r"(?:AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{20,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)"
        ),
        "Possible hardcoded secret or private key added in diff.",
    ),
    (
        Severity.WARNING,
        "silent_exception_swallow",
        re.compile(r"^\s*except(?:\s+Exception)?\s*:\s*(?:pass|\.\.\.)\s*$"),
        "Silent exception swallow detected; log, handle specifically, or re-raise.",
    ),
    (
        Severity.WARNING,
        "bare_except",
        re.compile(r"^\s*except\s*:\s*$"),
        "Bare 'except:' catches KeyboardInterrupt/SystemExit; catch specific exceptions.",
    ),
    (
        Severity.WARNING,
        "debug_leftover",
        re.compile(
            r"\b(?:breakpoint\s*\(\)|pdb\.set_trace\s*\(\)|console\.log\s*\(|debugger\s*;)"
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


def _normalize_diff_path(raw_path: str) -> str:
    cleaned = raw_path.strip()
    if cleaned.startswith(("a/", "b/")):
        return cleaned[2:]
    return cleaned


def analyze_diff(
    diff_text: str,
    protected_patterns: Sequence[str] = (),
) -> DiffReport:
    """Analyze a unified diff and return structured hygiene findings."""
    findings: list[DiffFinding] = []
    files_seen: list[str] = []
    current_file = "<unknown>"
    current_line = 0
    lines_added = 0
    lines_removed = 0

    for raw_line in diff_text.splitlines():
        if raw_line.startswith("+++ "):
            target = raw_line[4:].split("\t", 1)[0].strip()
            if target != "/dev/null":
                current_file = _normalize_diff_path(target)
                if current_file not in files_seen:
                    files_seen.append(current_file)
                    for pattern in protected_patterns:
                        if fnmatch.fnmatch(current_file, pattern):
                            findings.append(
                                DiffFinding(
                                    severity=Severity.BLOCKER,
                                    category="protected_file",
                                    file=current_file,
                                    line=0,
                                    detail=f"Modified protected path matching '{pattern}'.",
                                )
                            )
            continue

        if raw_line.startswith("--- "):
            continue

        hunk = _HUNK_HEADER_RE.match(raw_line)
        if hunk:
            current_line = int(hunk.group(1))
            continue

        if raw_line.startswith("+") and not raw_line.startswith("+++"):
            lines_added += 1
            added_code = raw_line[1:]
            for severity, category, pattern, detail in _ADDED_LINE_RULES:
                if pattern.search(added_code):
                    findings.append(
                        DiffFinding(
                            severity=severity,
                            category=category,
                            file=current_file,
                            line=current_line,
                            detail=detail,
                        )
                    )
            current_line += 1
        elif raw_line.startswith("-") and not raw_line.startswith("---"):
            lines_removed += 1
        elif raw_line.startswith(" "):
            current_line += 1

    if lines_added > MAX_RECOMMENDED_ADDED_LINES:
        findings.append(
            DiffFinding(
                severity=Severity.WARNING,
                category="oversized_diff",
                file="<diff>",
                line=0,
                detail=(
                    f"Diff adds {lines_added} lines (recommended <= {MAX_RECOMMENDED_ADDED_LINES}); "
                    "consider splitting into smaller reviewable commits."
                ),
            )
        )

    if len(files_seen) > MAX_RECOMMENDED_FILES:
        findings.append(
            DiffFinding(
                severity=Severity.WARNING,
                category="wide_blast_radius",
                file="<diff>",
                line=0,
                detail=(
                    f"Diff touches {len(files_seen)} files (recommended <= {MAX_RECOMMENDED_FILES}); "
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
        "--json",
        action="store_true",
        dest="as_json",
        help="Output structured JSON.",
    )
    args = parser.parse_args(argv)

    if args.source == "-":
        raw_text = sys.stdin.read()
    else:
        path = Path(args.source)
        if not path.is_file():
            print(f"Error: file not found: {path}", file=sys.stderr)
            return 2
        raw_text = path.read_text(encoding="utf-8")

    report = analyze_diff(raw_text, protected_patterns=args.protect)
    if args.as_json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(format_report(report))
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
