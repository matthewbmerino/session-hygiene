# Session Hygiene

[![CI](https://github.com/matthewbmerino/session-hygiene/actions/workflows/ci.yml/badge.svg)](https://github.com/matthewbmerino/session-hygiene/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Standard: agentskills.io](https://img.shields.io/badge/Standard-agentskills.io-0EA5E9.svg)](https://agentskills.io)

**A modular, cross-platform Agent Skills suite for AI session maintenance, clear writing, and clean engineering—built for Hermes Agent, Google Antigravity, OpenAI Codex, ChatGPT, Claude, Claude Code, and any `agentskills.io`-compatible tool.**

Most weak AI output is not a prompting problem. It comes from working on a **cluttered desk** (long threads full of stale drafts and topic switches), letting saved memory accumulate one-off notes, repeating failed retries in a poisoned thread, or accepting bloated prose and oversized code diffs.

This repository packages those habits into **three focused, zero-dependency skills** alongside optional Python standard-library audit tools.

---

## Included Skills

Each skill owns one job and loads on demand:

| Skill | Scope | What It Handles | CLI Tool |
| :--- | :--- | :--- | :--- |
| **[`session-hygiene`](./skills/session-hygiene/SKILL.md)** | Session Maintenance | Desk health checks (`Green`/`Yellow`/`Red`), lossless **Briefcase Handoffs**, Living State Docs, Memory Hygiene (keep vs. prune), the **2-Strike Pivot Rule**, **Second-Desk Cold Reviews**, and platform-accurate mode selection (`compact`, `compress`, `new`, `clear`, `plan`, `goal`, `swarm`, `schedule`). | `session_audit.py` |
| **[`clear-writing`](./skills/clear-writing/SKILL.md)** | Writing & Docs | Cuts filler openers, buzzwords, and LLM clichés; matches reply length to the weight of the ask; enforces grounded facts over guesswork; supports voice calibration from writing samples. | `slop_check.py` |
| **[`clean-engineering`](./skills/clean-engineering/SKILL.md)** | Software Engineering | Contract-first specs before multi-file edits, single responsibility with zero speculative abstractions, explicit error handling (no silent swallows), protected-file boundaries, and 4-lens diff reviews. | `diff_hygiene.py` |

> **Works with or without a terminal:** Every skill runs natively in chat-only apps even when code execution is disabled. The included stdlib Python 3.10+ scripts activate automatically in CLI and agent environments.

---

## What It Looks Like

### 1. Session Desk Audit (`session_audit.py`)

Running `session_audit.py` on a cluttered thread with mid-chat topic switches, repeated corrections, and an unsaved preference:

```text
Desk Status: RED (Health Score: 20/100)
Recommended Action: Save any durable preferences first, then start a new chat with a short Briefcase Handoff.
Before clearing: Save the recurring preferences/rules mentioned in this chat.
Why:
  - Conversation switched to a different topic mid-thread.
  - 2-Strike Pivot triggered (3 correction loops)—stop arguing in a cluttered thread and restart fresh with a cleaner prompt.
```

Desk statuses map to one action: `GREEN` = keep going, `YELLOW` = compact/compress, `RED` = save durable rules and start fresh with a Briefcase Handoff.

### 2. Clear Writing Before & After (`slop_check.py`)

**Before (41 words):**
```text
Great question! Our Q3 caching update is not just a performance patch, it's a pivotal step that seamlessly cuts read load. It's important to note that p95 API latency dropped from 420 ms to 110 ms after rollout. Hope this helps!
```

`slop_check.py` output on the draft above:
```text
Clarity Grade: HEAVY_SLOP (Score: 56/100, 41 words)
Findings (6):
  - [filler_opener] (line 1) 'Great question' -> Delete the throat-clearing opener and lead directly with the point.
  - [ai_cliche] (line 1) 'pivotal' -> Swap inflated vocabulary for a plain verb, noun, or concrete metric.
  - [ai_cliche] (line 1) 'seamlessly' -> Swap inflated vocabulary for a plain verb, noun, or concrete metric.
  - [dramatic_negation] (line 1) "is not just a performance patch, it's" -> State what it actually is in one direct sentence instead of a 'not just X, it's Y' contrast.
  - [empty_hedge] (line 1) "It's important to note that" -> Drop the lead-in phrase and keep the actual claim.
  - [sycophantic_closer] (line 1) 'Hope this helps' -> End cleanly on the final point or concrete next step.
```

**After (20 words):**
```text
The Q3 caching update cut read load and dropped p95 API latency from 420 ms to 110 ms after rollout.
```

`slop_check.py` output on the rewrite:
```text
Clarity Grade: CLEAN (Score: 100/100, 20 words)
No common AI-slop or filler tells detected.
```

---

## Installation

### Option 1: One-Command Installer (Hermes Agent, Antigravity, Codex CLI, Claude Code, Project Repos)

**macOS / Linux:**
```bash
git clone https://github.com/matthewbmerino/session-hygiene.git
cd session-hygiene

# Install into your tool:
./install.sh --target hermes
./install.sh --target antigravity-plugin
./install.sh --target codex
./install.sh --target claude-code

# Install a subset of skills:
./install.sh --target hermes --skills session-hygiene,clear-writing

# Or install into a single repository (.agents/skills/):
./install.sh --target project --project-dir /path/to/your-repo
```

**Windows (PowerShell):**
```powershell
.\install.ps1 -Target hermes
.\install.ps1 -Target antigravity-plugin
.\install.ps1 -Target codex
.\install.ps1 -Target claude-code
.\install.ps1 -Target project -ProjectDir C:\path\to\your-repo
```

**Custom paths & environment overrides:** Set `HERMES_HOME`, `ANTIGRAVITY_CONFIG_DIR`, `CODEX_HOME`, or `CLAUDE_CONFIG_DIR` to relocate the default base directory for a tool, or pass `--dest <path>` (`-Dest <path>` in PowerShell) to install directly into any custom directory. Add `--dry-run` (`-DryRun`) to preview resolved destinations before writing files.

### Option 2: Download Release ZIPs (No Command Line)

Download any package from the **[latest GitHub Release](https://github.com/matthewbmerino/session-hygiene/releases/latest)** (checksums included in `SHA256SUMS.txt`):

- `session-hygiene-skill.zip` — session maintenance, handoffs, and memory hygiene
- `clear-writing-skill.zip` — direct, filler-free emails, memos, and docs
- `clean-engineering-skill.zip` — clean-code invariants and diff reviews
- `session-hygiene-suite-antigravity.zip` — full Antigravity plugin bundle (all 3 skills, manifest, and icon)

Where to load them:
- **Hermes Agent:** Unzip into `~/.hermes/skills/` (or your project's `skills/` folder).
- **Google Antigravity:** Unzip `session-hygiene-suite-antigravity.zip` into `~/.gemini/config/plugins/session-hygiene` (or individual skill ZIPs into `~/.gemini/config/skills/`).
- **OpenAI Codex CLI:** Unzip into `~/.codex/skills/` (or `.agents/skills/` inside a repository).
- **ChatGPT (Web, Desktop, Team & Enterprise):** Copy the `SKILL.md` instructions into a **ChatGPT Project** or **Custom GPT** instructions field, and upload files from `references/` as Project knowledge files.
- **Claude (Web, Desktop, Team & Enterprise):** Open **Settings → Capabilities** (or **Customize**) → **Skills → Upload Skill** and select each `*-skill.zip`.
- **Claude Code / other `agentskills.io` agents:** Unzip into `~/.claude/skills/` or `.agents/skills/`.

---

## Example Prompts

Once installed, ask naturally:

- *"Check my desk status. Should I compact/compress or start fresh?"*
- *"Pack a Briefcase Handoff so I can continue this in a new session."*
- *"Explain compact, compress, new, plan, goal, and swarm in plain English."*
- *"Audit what I should keep vs. prune in my saved memory."*
- *"Tighten this draft and strip out any AI-sounding filler."*
- *"Review my current git diff for clean engineering and safety issues."*

---

## CLI Audit Tools

Every helper script uses **Python 3 standard library only** (`pip install` is never required) and supports both readable text and `--json`:

```bash
# 1. Audit a chat transcript (JSONL, JSON, Markdown, or text)
#    Platforms: hermes | antigravity | codex | chatgpt | claude | claude-code | generic
python3 skills/session-hygiene/scripts/session_audit.py chat.md --platform hermes

# 2. Scan a draft for AI clichés, filler openers, and monotonous rhythm
python3 skills/clear-writing/scripts/slop_check.py draft_memo.md

# 3. Inspect a git diff for silent swallows, debug leftovers, secrets, or protected files
git diff | python3 skills/clean-engineering/scripts/diff_hygiene.py - --protect "migrations/*"
```

### Tuning Rules & Suppressing False Positives

Both `slop_check.py` and `diff_hygiene.py` support repeatable CLI overrides and targeted inline comments:

- **`slop_check.py`**
  - `--ignore-rule <category>` (repeatable): skip any rule (`ai_cliche`, `dramatic_negation`, `em_dash_overuse`, `empty_hedge`, `filler_opener`, `monotonous_rhythm`, `sycophantic_closer`).
  - `--ignore-term <word>` (repeatable, case-insensitive): allow domain vocabulary such as `--ignore-term tapestry`.
  - Inline line suppression: append `<!-- slop-check: ignore -->` in Markdown/HTML or `# slop-check: ignore` in plain text.
- **`diff_hygiene.py`**
  - `--ignore-rule <category>` (repeatable): skip any rule (`bare_except`, `debug_leftover`, `oversized_diff`, `possible_secret`, `protected_file`, `silent_exception_swallow`, `unresolved_marker`, `wide_blast_radius`).
  - Threshold & boundary flags: `--max-added-lines <N>` (default `400`), `--max-files <N>` (default `12`), and `--protect <glob>` (repeatable).
  - Inline line suppression: add `# diff-hygiene: ignore` or `// diff-hygiene: ignore` (also `/* ... */`, `-- ...`, `<!-- ... -->`) on an intentional line. Inline comments **never** suppress `BLOCKER` findings (`possible_secret` or `protected_file`).

---

## Architecture & Engineering Principles

```text
session-hygiene/
├── skills/                          # Canonical agentskills.io packages (single source of truth)
│   ├── session-hygiene/             # SKILL.md + references/ + scripts/session_audit.py
│   ├── clear-writing/               # SKILL.md + references/ + scripts/slop_check.py
│   └── clean-engineering/           # SKILL.md + references/ + scripts/diff_hygiene.py
├── packaging/antigravity/           # Antigravity plugin.json + vector logo.svg
├── tools/build_dist.py              # Spec validator + privacy/leak gate + deterministic ZIP builder
├── tests/                           # Full stdlib unittest suite (parsers, scoring, spec, packaging)
├── install.sh / install.ps1         # Selective macOS/Linux & Windows installers (--dry-run supported)
└── .github/workflows/               # CI matrix (Python 3.10–3.13) + tag-triggered GitHub Releases
```

Key design choices:
- **Progressive disclosure:** Every `SKILL.md` stays concise (~90–130 lines), moving lookup tables and templates into `references/` so skills never bloat the context they protect.
- **Reproducible archives:** `tools/build_dist.py` enforces the `agentskills.io` schema, validates all internal Markdown links, runs a privacy/leak gate, normalizes ZIP timestamps and permissions, and emits `SHA256SUMS.txt`.
- **Clean separation of logic and I/O:** Parsing, scoring, and formatting live in typed, pure functions covered by automated unit tests.

### Development & Verification

```bash
python3 -m unittest discover -s tests -v
python3 tools/build_dist.py --check-only
python3 tools/build_dist.py
```

---

## License

[MIT](./LICENSE)
