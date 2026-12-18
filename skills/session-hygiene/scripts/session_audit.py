#!/usr/bin/env python3
"""Objective, zero-dependency session hygiene analyzer.

Reads a chat transcript (JSONL, JSON message array, Markdown chat log, or plain
text) and produces a plain-English Desk Status (Green / Yellow / Red) with
platform-accurate maintenance recommendations.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Sequence


class Platform(str, Enum):
    CLAUDE = "claude"
    CLAUDE_CODE = "claude-code"
    CODEX = "codex"
    CHATGPT = "chatgpt"
    HERMES = "hermes"
    ANTIGRAVITY = "antigravity"
    GENERIC = "generic"


class HealthStatus(str, Enum):
    GREEN = "green"
    YELLOW = "yellow"
    RED = "red"


class ActionKind(str, Enum):
    KEEP_GOING = "keep_going"
    COMPACT = "compact"
    START_FRESH = "start_fresh"


@dataclass(frozen=True)
class Message:
    role: str
    content: str


@dataclass(frozen=True)
class AuditThresholds:
    """Explicit scoring thresholds so tuning never involves scattered literals."""

    yellow_turns: int = 16
    red_turns: int = 34
    yellow_tokens: int = 12_000
    red_tokens: int = 32_000
    large_paste_chars: int = 3_000
    min_turns_for_lexical_drift: int = 6
    lexical_drift_overlap_cutoff: float = 0.08
    yellow_score_cutoff: int = 75
    red_score_cutoff: int = 45


DEFAULT_THRESHOLDS = AuditThresholds()

_CORRECTION_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bno[,.]?\s+i\s+meant\b",
        r"\bnot\s+what\s+i\s+(asked|meant|wanted)\b",
        r"\bstill\s+(wrong|broken|failing|not\s+working)\b",
        r"\byou\s+(forgot|missed|ignored)\b",
        r"(?:^|[.!?]\s+)(?:please\s+)?try\s+again\b(?![\s,]+later\b)",
        r"\b(?:let'?s|please)\s+start\s+over\b|(?:^|[.!?]\s+)start\s+over(?:\s*[,.!?]|$)",
        r"\bgoing\s+in\s+circles\b",
        r"\bthat'?s\s+still\s+not\b",
    )
)

_TOPIC_SHIFT_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"(?:^|[.!?]\s+)unrelated(?:\s+(?:question|topic|note|request|task))?\s*[:,]|\bon\s+an?\s+unrelated\s+(?:note|topic)\b|\bunrelated\s+(?:question|topic)\b",
        r"(?:^|[.!?]\s+)new\s+(?:topic|task)\s*[:,-]|\b(?:start(?:ing)?|move|moving|switch(?:ing)?)\s+(?:to\s+)?a\s+(?:different|new)\s+(?:topic|task)\b|\b(?:different|new)\s+topic\b",
        r"\bswitch(ing)?\s+(gears|topics|tasks)\b",
        r"\b(?:changing|change)\s+(?:the\s+)?subject\b(?!\s+(?:line|header|field|of\s+(?:this|the)\s+(?:email|message|draft)))",
        r"\bon\s+another\s+note\b",
        r"\bcompletely\s+separate\s+(?:topic|question|task|subject|request)\b",
        r"\bforget\s+that[,.]?\s+(now|let'?s)\b",
    )
)

_REUSABLE_RULE_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bfrom\s+now\s+on\b",
        r"\balways\s+(use|write|format|keep|include|avoid)\b",
        r"\bnever\s+(use|write|include|send|assume)\b",
        r"\bremember\s+(that|to)\b",
        r"\bevery\s+time\s+you\s+(?:write|reply|respond|answer|format|generate|draft|output|create|review|summarize)\b",
        r"\bour\s+(team|company|brand|house)\s+(style|tone|format|standard)\b",
    )
)

_ROLE_HEADER_RE = re.compile(
    r"^(?:#{1,4}\s*)?"
    r"(?:\*\*\s*(?P<bold_role>user|human|assistant|model|ai|system)\s*:\s*\*\*"
    r"|(?:\*\*)?(?P<plain_role>user|human|assistant|model|ai|system)(?:\*\*)?\s*:)"
    r"\s*(?P<rest>.*)$",
    re.IGNORECASE,
)

_STOPWORDS: frozenset[str] = frozenset(
    {
        "about", "after", "again", "also", "been", "before", "being", "could",
        "does", "doing", "done", "each", "from", "have", "here", "into", "just",
        "like", "make", "more", "need", "only", "other", "over", "please", "same",
        "should", "some", "still", "such", "than", "that", "their", "them", "then",
        "there", "these", "they", "thing", "think", "this", "those", "very", "want",
        "were", "what", "when", "where", "which", "while", "will", "with", "would",
        "your",
    }
)

_PLATFORM_COMMANDS: dict[Platform, dict[ActionKind, str]] = {
    Platform.CLAUDE: {
        ActionKind.KEEP_GOING: "Keep going in this chat—no maintenance needed.",
        ActionKind.COMPACT: (
            "Generate a Briefcase Handoff, click New Chat (in the same Project if "
            "used), and paste the Briefcase as message #1."
        ),
        ActionKind.START_FRESH: (
            "Save any lasting preferences to Project Instructions or Memory, "
            "click New Chat, and paste a Briefcase Handoff if continuing work."
        ),
    },
    Platform.CLAUDE_CODE: {
        ActionKind.KEEP_GOING: "Keep going—no maintenance needed.",
        ActionKind.COMPACT: "Run `/compact` with a short keep/drop focus note.",
        ActionKind.START_FRESH: (
            "Save any lasting rules with `/memory`, run `/clear`, and paste a "
            "Briefcase Handoff if continuing work."
        ),
    },
    Platform.CODEX: {
        ActionKind.KEEP_GOING: "Keep going—no maintenance needed.",
        ActionKind.COMPACT: "Run `/compact` to summarize and free up desk space.",
        ActionKind.START_FRESH: (
            "Save any lasting repo rules in `AGENTS.md` (or `/memories`), run "
            "`/new` (or `/clear`), and paste a Briefcase Handoff if continuing work."
        ),
    },
    Platform.CHATGPT: {
        ActionKind.KEEP_GOING: "Keep going in this chat—no maintenance needed.",
        ActionKind.COMPACT: (
            "Generate a Briefcase Handoff, click New Chat (in the same Project if "
            "used), and paste the Briefcase as message #1."
        ),
        ActionKind.START_FRESH: (
            "Save any lasting preferences to Project Instructions, Custom Instructions, "
            "or Saved Memory, click New Chat, and paste a Briefcase Handoff if continuing work."
        ),
    },
    Platform.HERMES: {
        ActionKind.KEEP_GOING: "Keep going—no maintenance needed.",
        ActionKind.COMPACT: "Run `/compress` (or `/compress focus <topic>`).",
        ActionKind.START_FRESH: (
            "Save any lasting workflow with `/learn` (or `/memory`), run `/new`, "
            "and paste a Briefcase Handoff if continuing work."
        ),
    },
    Platform.ANTIGRAVITY: {
        ActionKind.KEEP_GOING: "Keep going—no maintenance needed.",
        ActionKind.COMPACT: "Run `/compact` to summarize and free up desk space.",
        ActionKind.START_FRESH: (
            "Save any lasting lesson with `/learn`, start a New Conversation, "
            "and paste a Briefcase Handoff if continuing work."
        ),
    },
    Platform.GENERIC: {
        ActionKind.KEEP_GOING: "Keep going—no maintenance needed.",
        ActionKind.COMPACT: (
            "Use your tool's compact/compress command, or carry a short summary "
            "into a fresh chat."
        ),
        ActionKind.START_FRESH: (
            "Save any durable preferences first, then start a new chat with a "
            "short Briefcase Handoff."
        ),
    },
}


@dataclass(frozen=True)
class AuditMetrics:
    turn_count: int
    user_turns: int
    estimated_tokens: int
    correction_loops: int
    explicit_topic_shifts: int
    lexical_drift_detected: bool
    large_paste_count: int
    reusable_rule_signals: int


@dataclass(frozen=True)
class AuditReport:
    platform: Platform
    status: HealthStatus
    health_score: int
    primary_action: ActionKind
    save_rules_first: bool
    command_hint: str
    reasons: tuple[str, ...]
    metrics: AuditMetrics

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["platform"] = self.platform.value
        payload["status"] = self.status.value
        payload["primary_action"] = self.primary_action.value
        return payload


def _normalize_role(raw_role: str) -> str:
    lowered = raw_role.strip().lower()
    if lowered in {"user", "human"}:
        return "user"
    if lowered in {"assistant", "model", "ai"}:
        return "assistant"
    return lowered or "unknown"


def _extract_content_text(value: Any, _depth: int = 0) -> str:
    if _depth > 6 or value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts = [
            extracted
            for item in value
            if (extracted := _extract_content_text(item, _depth + 1))
        ]
        return "\n".join(parts)
    if isinstance(value, dict):
        for key in ("text", "content", "value", "parts"):
            if key in value and value[key] is not None:
                extracted = _extract_content_text(value[key], _depth + 1)
                if extracted:
                    return extracted
    return ""


def _message_from_record(record: Any) -> Message | None:
    if not isinstance(record, dict):
        return None
    if "message" in record and isinstance(record["message"], dict):
        record = record["message"]
    role = record.get("role") or record.get("sender") or record.get("author")
    raw_content = record.get("content")
    if raw_content is None:
        raw_content = record.get("text")
    if raw_content is None:
        raw_content = record.get("parts")
    content = _extract_content_text(raw_content)
    if not content.strip():
        return None
    role_str = role if isinstance(role, str) else "unknown"
    return Message(role=_normalize_role(role_str), content=content.strip())


def _try_parse_json(raw_text: str) -> list[Message] | None:
    stripped = raw_text.lstrip("\ufeff").strip()
    if not stripped:
        return []
    if stripped.startswith("[") or stripped.startswith("{"):
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, list):
            messages = [m for item in parsed if (m := _message_from_record(item)) is not None]
            if messages or len(parsed) == 0:
                return messages
        elif isinstance(parsed, dict):
            nested = next(
                (
                    parsed[key]
                    for key in ("messages", "conversation", "items")
                    if isinstance(parsed.get(key), list)
                ),
                None,
            )
            if isinstance(nested, list):
                messages = [m for item in nested if (m := _message_from_record(item)) is not None]
                if messages or len(nested) == 0:
                    return messages
            single = _message_from_record(parsed)
            if single is not None:
                return [single]

    # Try JSONL line-by-line (ignoring malformed/truncated lines)
    jsonl_messages: list[Message] = []
    valid_json_dicts = 0
    non_empty_lines = [line for line in stripped.splitlines() if line.strip()]
    for line in non_empty_lines:
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        valid_json_dicts += 1
        msg = _message_from_record(obj)
        if msg is not None:
            jsonl_messages.append(msg)

    if valid_json_dicts > 0 and (
        valid_json_dicts >= len(non_empty_lines) * 0.5
        or (len(jsonl_messages) > 0 and valid_json_dicts >= 2)
    ):
        return jsonl_messages
    return None


def _parse_markdown_or_text(raw_text: str) -> list[Message]:
    messages: list[Message] = []
    current_role: str | None = None
    buffer: list[str] = []

    for line in raw_text.splitlines():
        match = _ROLE_HEADER_RE.match(line.strip())
        if match:
            if current_role is not None and any(part.strip() for part in buffer):
                messages.append(Message(role=current_role, content="\n".join(buffer).strip()))
            matched_role = match.group("bold_role") or match.group("plain_role")
            current_role = _normalize_role(matched_role)
            first_part = match.group("rest").strip()
            buffer = [first_part] if first_part else []
        else:
            buffer.append(line)

    if current_role is not None and any(part.strip() for part in buffer):
        messages.append(Message(role=current_role, content="\n".join(buffer).strip()))

    if messages:
        return messages

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", raw_text.strip()) if p.strip()]
    return [Message(role="user", content=p) for p in paragraphs]


def parse_transcript(raw_text: str) -> list[Message]:
    """Parse JSON, JSONL, Markdown chat logs, or plain text into Messages."""
    cleaned = raw_text.lstrip("\ufeff")
    parsed_json = _try_parse_json(cleaned)
    if parsed_json is not None:
        return parsed_json
    return _parse_markdown_or_text(cleaned)


def _content_keywords(texts: Sequence[str]) -> set[str]:
    words: set[str] = set()
    for text in texts:
        for token in re.findall(r"[a-zA-Z]{4,}", text.lower()):
            if token not in _STOPWORDS:
                words.add(token)
    return words


def _detect_lexical_drift(
    user_texts: Sequence[str],
    thresholds: AuditThresholds,
) -> bool:
    if len(user_texts) < thresholds.min_turns_for_lexical_drift:
        return False
    window = max(2, len(user_texts) // 3)
    early_words = _content_keywords(user_texts[:window])
    late_words = _content_keywords(user_texts[-window:])
    if len(early_words) < 5 or len(late_words) < 5:
        return False
    union = early_words | late_words
    overlap = len(early_words & late_words) / len(union)
    return overlap < thresholds.lexical_drift_overlap_cutoff


def _count_matching_messages(
    texts: Sequence[str],
    patterns: Sequence[re.Pattern[str]],
) -> int:
    return sum(1 for text in texts if any(p.search(text) for p in patterns))


def extract_metrics(
    messages: Sequence[Message],
    thresholds: AuditThresholds = DEFAULT_THRESHOLDS,
) -> AuditMetrics:
    total_chars = sum(len(m.content) for m in messages)
    estimated_tokens = math.ceil(total_chars / 4) if total_chars > 0 else 0
    user_texts = [m.content for m in messages if m.role == "user"]

    return AuditMetrics(
        turn_count=len(messages),
        user_turns=len(user_texts),
        estimated_tokens=estimated_tokens,
        correction_loops=_count_matching_messages(user_texts, _CORRECTION_PATTERNS),
        explicit_topic_shifts=_count_matching_messages(user_texts, _TOPIC_SHIFT_PATTERNS),
        lexical_drift_detected=_detect_lexical_drift(user_texts, thresholds),
        large_paste_count=sum(
            1 for text in user_texts if len(text) >= thresholds.large_paste_chars
        ),
        reusable_rule_signals=_count_matching_messages(user_texts, _REUSABLE_RULE_PATTERNS),
    )


def evaluate_session(
    metrics: AuditMetrics,
    platform: Platform = Platform.GENERIC,
    thresholds: AuditThresholds = DEFAULT_THRESHOLDS,
) -> AuditReport:
    """Compute a deterministic health grade and single best maintenance action."""
    penalties = 0
    reasons: list[str] = []

    if metrics.turn_count >= thresholds.red_turns:
        penalties += 40
        reasons.append(f"Very long conversation ({metrics.turn_count} messages on the desk).")
    elif metrics.turn_count >= thresholds.yellow_turns:
        penalties += 25
        reasons.append(f"Conversation is getting long ({metrics.turn_count} messages).")

    if metrics.estimated_tokens >= thresholds.red_tokens:
        penalties += 40
        reasons.append(
            f"Heavy text volume (~{metrics.estimated_tokens:,} estimated tokens) increases drift and usage."
        )
    elif metrics.estimated_tokens >= thresholds.yellow_tokens:
        penalties += 25
        reasons.append(
            f"Noticeable text volume (~{metrics.estimated_tokens:,} estimated tokens) building up."
        )

    if metrics.explicit_topic_shifts > 0:
        penalties += 40
        reasons.append("Conversation switched to a different topic mid-thread.")
    elif metrics.lexical_drift_detected:
        penalties += 25
        reasons.append("Recent messages look unrelated to how this chat started.")

    if metrics.correction_loops >= 2:
        penalties += 40
        reasons.append(
            f"2-Strike Pivot triggered ({metrics.correction_loops} correction loops)—stop arguing in a cluttered thread and restart fresh with a cleaner prompt."
        )
    elif metrics.correction_loops == 1:
        penalties += 10
        reasons.append("One correction turn detected; worth keeping an eye on clarity.")

    if metrics.large_paste_count >= 2:
        penalties += 15
        reasons.append(
            f"{metrics.large_paste_count} large pasted blocks are taking up desk space."
        )

    score = max(0, 100 - penalties)

    if (
        score <= thresholds.red_score_cutoff
        or metrics.explicit_topic_shifts > 0
        or metrics.correction_loops >= 2
    ):
        status = HealthStatus.RED
        primary_action = ActionKind.START_FRESH
    elif score <= thresholds.yellow_score_cutoff:
        status = HealthStatus.YELLOW
        primary_action = ActionKind.COMPACT
    else:
        status = HealthStatus.GREEN
        primary_action = ActionKind.KEEP_GOING

    if not reasons:
        if metrics.turn_count == 0:
            reasons.append("No messages found in transcript; nothing to clean up.")
        else:
            reasons.append("Desk looks tidy: focused topic, low clutter, and smooth momentum.")

    save_rules_first = (
        metrics.reusable_rule_signals > 0 and primary_action == ActionKind.START_FRESH
    )

    return AuditReport(
        platform=platform,
        status=status,
        health_score=score,
        primary_action=primary_action,
        save_rules_first=save_rules_first,
        command_hint=_PLATFORM_COMMANDS[platform][primary_action],
        reasons=tuple(reasons),
        metrics=metrics,
    )


def format_report(report: AuditReport) -> str:
    """Render a calm, plain-English report."""
    lines = [
        f"Desk Status: {report.status.value.upper()} (Health Score: {report.health_score}/100)",
        f"Recommended Action: {report.command_hint}",
    ]
    if report.save_rules_first:
        lines.append(
            "Before clearing: Save the recurring preferences/rules mentioned in this chat."
        )
    lines.append("Why:")
    for reason in report.reasons:
        lines.append(f"  - {reason}")
    return "\n".join(lines)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="session_audit.py",
        description="Evaluate AI chat session hygiene and recommend one plain-English action.",
    )
    parser.add_argument(
        "source",
        help="Path to a transcript file (JSONL, JSON, Markdown, or text), or '-' for stdin.",
    )
    parser.add_argument(
        "--platform",
        choices=[p.value for p in Platform],
        default=Platform.GENERIC.value,
        help="Target AI tool for exact command recommendations (default: generic).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output structured JSON instead of plain text.",
    )
    return parser


def _read_stdin_text() -> str:
    buffer = getattr(sys.stdin, "buffer", None)
    if buffer is not None:
        return buffer.read().decode("utf-8-sig", errors="replace")
    return sys.stdin.read()


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.source == "-":
        try:
            raw_text = _read_stdin_text()
        except OSError as exc:
            print(f"Error: could not read stdin: {exc}", file=sys.stderr)
            return 2
    else:
        path = Path(args.source)
        if not path.is_file():
            print(f"Error: file not found: {path}", file=sys.stderr)
            return 2
        try:
            raw_text = path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError as exc:
            print(f"Error: could not read {path}: {exc}", file=sys.stderr)
            return 2

    messages = parse_transcript(raw_text)
    metrics = extract_metrics(messages)
    report = evaluate_session(metrics, platform=Platform(args.platform))

    if args.as_json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(format_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
