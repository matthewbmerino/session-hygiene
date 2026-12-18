# Session Hygiene

[![CI](https://github.com/matthewbmerino/session-hygiene/actions/workflows/ci.yml/badge.svg)](https://github.com/matthewbmerino/session-hygiene/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Standard: agentskills.io](https://img.shields.io/badge/Standard-agentskills.io-0EA5E9.svg)](https://agentskills.io)

**A modular, cross-platform Agent Skills suite for AI session maintenance, clear writing, and clean engineering—built for Hermes Agent, Google Antigravity, Claude, Claude Code, and any `agentskills.io`-compatible tool.**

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

> **Works with or without a terminal:** Every skill runs natively in chat-only apps even when code execution is disabled. The included stdlib Python 3.9+ scripts activate automatically in CLI and agent environments.

---

## Installation

### Option 1: One-Command Installer (Hermes Agent, Antigravity, Claude Code, Project Repos)

**macOS / Linux:**
```bash
git clone https://github.com/matthewbmerino/session-hygiene.git
cd session-hygiene

# Install into your tool:
./install.sh --target hermes
./install.sh --target antigravity-plugin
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
.\install.ps1 -Target claude-code
.\install.ps1 -Target project -ProjectDir C:\path\to\your-repo
```

### Option 2: Download Release ZIPs (No Command Line)

Download any package from the **[latest GitHub Release](https://github.com/matthewbmerino/session-hygiene/releases/latest)** (checksums included in `SHA256SUMS.txt`):

- `session-hygiene-skill.zip` — session maintenance, handoffs, and memory hygiene
- `clear-writing-skill.zip` — direct, filler-free emails, memos, and docs
- `clean-engineering-skill.zip` — clean-code invariants and diff reviews
- `session-hygiene-suite-antigravity.zip` — full Antigravity plugin bundle (all 3 skills, manifest, and icon)

Where to load them:
- **Hermes Agent:** Unzip into `~/.hermes/skills/` (or your project's `skills/` folder).
- **Google Antigravity:** Unzip `session-hygiene-suite-antigravity.zip` into `~/.gemini/config/plugins/session-hygiene` (or individual skill ZIPs into `~/.gemini/config/skills/`).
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
#    Platforms: hermes | antigravity | claude | claude-code | generic
python3 skills/session-hygiene/scripts/session_audit.py chat.md --platform hermes

# 2. Scan a draft for AI clichés, filler openers, and monotonous rhythm
python3 skills/clear-writing/scripts/slop_check.py draft_memo.md

# 3. Inspect a git diff for silent swallows, debug leftovers, secrets, or protected files
git diff | python3 skills/clean-engineering/scripts/diff_hygiene.py - --protect "migrations/*"
```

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
└── .github/workflows/               # CI matrix (Python 3.10–3.12) + tag-triggered GitHub Releases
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
