#!/usr/bin/env python3
"""Zero-dependency prose clarity and AI-slop checker.

Scans a Markdown or plain-text draft for filler openers, overused AI/corporate
cliches, dramatic negation patterns, sycophantic closers, excessive em-dash
density, and monotonous sentence rhythm.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Sequence


class ClarityGrade(str, Enum):
    CLEAN = "clean"
    NEEDS_TRIM = "needs_trim"
    HEAVY_SLOP = "heavy_slop"


@dataclass(frozen=True)
class SlopFinding:
    category: str
    line: int
    matched: str
    suggestion: str


@dataclass(frozen=True)
class SlopReport:
    grade: ClarityGrade
    clarity_score: int
    word_count: int
    sentence_count: int
    em_dash_per_100_words: float
    sentence_length_cv: float | None
    findings: tuple[SlopFinding, ...]

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["grade"] = self.grade.value
        return payload


_RULE_SPECS: tuple[tuple[str, re.Pattern[str], str, int], ...] = (
    (
        "filler_opener",
        re.compile(
            r"\b(great question|certainly!|i'?d be happy to|in today'?s (fast-paced|rapidly evolving|ever-changing) (world|landscape|environment))\b",
            re.IGNORECASE,
        ),
        "Delete the throat-clearing opener and lead directly with the point.",
        10,
    ),
    (
        "ai_cliche",
        re.compile(
            r"\b(delve|tapestry|testament|pivotal|underscore[sd]?|multifaceted|realm|foster(?:ing|s|ed)?|beacon|intricate|interplay|embark|game-?changer|paradigm shift|seamlessly|holistic approach)\b",
            re.IGNORECASE,
        ),
        "Swap inflated vocabulary for a plain verb, noun, or concrete metric.",
        6,
    ),
    (
        "dramatic_negation",
        re.compile(
            r"\b(?:is\s+not|isn'?t|are\s+not|aren'?t|it'?s\s+not|that'?s\s+not)\s+(?:just|merely|only)\s+[^.!?\n]{2,60}(?:—|--|;|,)\s*(?:it'?s|they'?re|but)\b",
            re.IGNORECASE,
        ),
        "State what it actually is in one direct sentence instead of a 'not just X, it's Y' contrast.",
        8,
    ),
    (
        "empty_hedge",
        re.compile(
            r"\b(it is (important|worth) (to note|noting|mentioning) that|needless to say)\b",
            re.IGNORECASE,
        ),
        "Drop the lead-in phrase and keep the actual claim.",
        6,
    ),
    (
        "sycophantic_closer",
        re.compile(
            r"\b(i hope this helps|hope this helps|let me know if you'?d like me to (dive deeper|explore)|feel free to reach out if you have any (further )?questions)\b",
            re.IGNORECASE,
        ),
        "End cleanly on the final point or concrete next step.",
        8,
    ),
)

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_WORD_RE = re.compile(r"\b[\w'-]+\b")
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_EM_DASH_RE = re.compile(r"—|\s--\s")


def _strip_code_blocks(text: str) -> str:
    """Ignore fenced code blocks and inline code spans so flags/identifiers are not flagged."""
    out_lines: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            out_lines.append("")
            continue
        out_lines.append("" if in_fence else _INLINE_CODE_RE.sub("", line))
    return "\n".join(out_lines)


def _sentence_lengths(prose: str) -> list[int]:
    cleaned_lines = [
        line.strip()
        for line in prose.splitlines()
        if line.strip() and not line.lstrip().startswith(("#", "|", ">", "-", "*"))
    ]
    joined = " ".join(cleaned_lines)
    if not joined:
        return []
    lengths: list[int] = []
    for sentence in _SENTENCE_SPLIT_RE.split(joined):
        words = _WORD_RE.findall(sentence)
        if len(words) >= 3:
            lengths.append(len(words))
    return lengths


def analyze_text(raw_text: str) -> SlopReport:
    """Analyze prose for AI tells, filler, em-dash overuse, and rhythm monotony."""
    prose = _strip_code_blocks(raw_text)
    words = _WORD_RE.findall(prose)
    word_count = len(words)

    findings: list[SlopFinding] = []
    penalty = 0

    for line_no, line in enumerate(prose.splitlines(), start=1):
        if not line.strip():
            continue
        for category, pattern, suggestion, weight in _RULE_SPECS:
            for match in pattern.finditer(line):
                findings.append(
                    SlopFinding(
                        category=category,
                        line=line_no,
                        matched=match.group(0),
                        suggestion=suggestion,
                    )
                )
                penalty += weight

    em_dash_count = len(_EM_DASH_RE.findall(prose))
    em_dash_rate = round((em_dash_count / word_count) * 100, 2) if word_count > 0 else 0.0
    if word_count >= 60 and em_dash_rate > 1.8:
        penalty += 10
        findings.append(
            SlopFinding(
                category="em_dash_overuse",
                line=0,
                matched=f"{em_dash_count} em-dashes ({em_dash_rate}/100 words)",
                suggestion="Replace repeated em-dashes with periods, commas, or cleaner sentence breaks.",
            )
        )

    sent_lengths = _sentence_lengths(prose)
    cv: float | None = None
    if len(sent_lengths) >= 5:
        mean_len = statistics.mean(sent_lengths)
        if mean_len > 0:
            cv = round(statistics.pstdev(sent_lengths) / mean_len, 3)
            if cv < 0.18:
                penalty += 8
                findings.append(
                    SlopFinding(
                        category="monotonous_rhythm",
                        line=0,
                        matched=f"uniform sentence lengths (CV={cv})",
                        suggestion="Vary sentence lengths—mix crisp short lines with medium ones.",
                    )
                )

    score = max(0, 100 - min(penalty, 100))
    if score >= 85:
        grade = ClarityGrade.CLEAN
    elif score >= 60:
        grade = ClarityGrade.NEEDS_TRIM
    else:
        grade = ClarityGrade.HEAVY_SLOP

    return SlopReport(
        grade=grade,
        clarity_score=score,
        word_count=word_count,
        sentence_count=len(sent_lengths),
        em_dash_per_100_words=em_dash_rate,
        sentence_length_cv=cv,
        findings=tuple(findings),
    )


def format_report(report: SlopReport) -> str:
    lines = [
        f"Clarity Grade: {report.grade.value.upper()} (Score: {report.clarity_score}/100, {report.word_count} words)",
    ]
    if not report.findings:
        lines.append("No common AI-slop or filler tells detected.")
        return "\n".join(lines)

    lines.append(f"Findings ({len(report.findings)}):")
    for item in report.findings:
        loc = f"line {item.line}" if item.line > 0 else "document"
        lines.append(f"  - [{item.category}] ({loc}) {item.matched!r} -> {item.suggestion}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="slop_check.py",
        description="Check a draft for AI-slop tells, corporate filler, and monotonous rhythm.",
    )
    parser.add_argument(
        "source",
        help="Path to a Markdown or text file, or '-' for stdin.",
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

    report = analyze_text(raw_text)
    if args.as_json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(format_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
