---
name: clean-engineering
description: >-
  Enforces clean-code design discipline, contract-first specs, explicit error
  handling, protected-file boundaries, and independent diff verification for
  AI-assisted software engineering. Use when planning multi-file changes,
  implementing features, refactoring messy code, reviewing a git diff, or
  preventing over-engineered AI code. Do not trigger for prose editing
  or general Q&A.
license: MIT
compatibility: >-
  Works in any coding or agent environment with zero dependencies (Hermes Agent,
  Antigravity, OpenAI Codex, ChatGPT, Claude Code, Claude, and any
  agentskills.io-compatible tool). Optional Python 3.10+ diff hygiene script
  included for CLI environments.
metadata:
  author: matthewbmerino
  version: "1.1.1"
  category: engineering
---

# Clean Engineering

Produce code a senior maintainer would be glad to inherit six months from now: small, explicit, testable, and free of speculative abstractions or silent failure paths.

## Five Core Invariants

1. **Contract before multi-file edits.** Before touching 3+ files, state: files to create/modify, public interfaces & invariants, protected files that must not be touched, and exact verification commands.
2. **Single responsibility, zero speculative bloat.** Solve the real problem cleanly. Do not add wrapper classes, plugin frameworks, feature flags, or config layers for hypothetical future requirements.
3. **Fail loudly, never silently.** Do not swallow exceptions (`except Exception: pass`), fabricate placeholder data on errors, or hide missing configuration behind silent fallbacks.
4. **Reversible defaults, guarded blast radius.** Execute small, clearly reversible changes directly. Always pause and show a dry-run or explicit plan before destructive deletes, schema drops, or irreversible external actions.
5. **Never rubber-stamp "done."** Inspect the actual diff, verify edge cases and error paths directly, and run real tests before reporting completion.

---

## Workflow 1: Contract-First Build (Multi-File Features)

1. **Scope tightly:** Name the exact files, inputs/outputs, invariants, and protected files.
2. **Separate pure logic from I/O:** Keep parsing, business rules, and scoring in pure functions with explicit types so they can be unit-tested without mocks or live services.
3. **Avoid magic literals:** Put thresholds, limits, and command tables in named constants or frozen dataclasses.
4. **Keep diffs small:** If a change grows past ~400 added lines across many modules, split it into coherent commits or phases.

---

## Workflow 2: Four-Lens Diff Review & Cleanup

Before finalizing a branch or when asked to simplify/review changes, audit the diff through four narrow lenses from [references/review-checklist.md](./references/review-checklist.md):

1. **Correctness & Failure Modes:** Edge cases, off-by-one bounds, error propagation, concurrency/idempotency.
2. **Simplicity & Reuse:** Dead code, duplicate logic, overly deep nesting, unnecessary abstractions.
3. **Blast Radius & Safety:** Unintended edits to unrelated or protected files, debug leftovers, hardcoded secrets.
4. **Verification Proof:** Tests cover both happy paths and failure/boundary cases, and actually ran green.

*Optional CLI check:* If terminal access is available, pipe a unified diff into [scripts/diff_hygiene.py](./scripts/diff_hygiene.py):

```bash
git diff | python3 scripts/diff_hygiene.py -
```

---

## Workflow 3: Honest Completion Report

When finished, report concisely:
- **What changed** (files and core behavior—no narration of every tool call)
- **What was verified** (exact test/check commands and results)
- **Any open risks or assumptions** (state plainly if anything could not be verified)
