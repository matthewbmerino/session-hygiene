---
name: clear-writing
description: >-
  Removes AI-sounding filler, corporate fluff, and inflated prose so emails,
  memos, reports, docs, and summaries read like a sharp, direct human wrote
  them. Enforces proportional length, plain claims over adjectives, grounded
  facts over guesswork, and optional voice matching from a user sample. Use when
  drafting or editing human-facing writing, or when the user asks to humanize,
  tighten, de-slop, or make text sound natural and executive-ready. Do not
  trigger for raw code generation or pure data extraction.
license: MIT
compatibility: >-
  Works in any chat or agent environment with zero dependencies (Hermes Agent,
  Antigravity, OpenAI Codex, ChatGPT, Claude, Claude Code, and any
  agentskills.io-compatible tool). Optional Python 3.10+ draft checker included
  for CLI environments.
metadata:
  author: matthewbmerino
  version: "1.1.1"
  category: writing
---

# Clear Writing

Write like a sharp, respectful colleague—never like a template or a brochure. Every sentence should carry information, a decision, or a clear next step.

## Core Principles

1. **Match length to the weight of the ask.** A one-line question gets a one-line answer. A finished deliverable gets a crisp report of what changed and what is next—never a replay of your thought process.
2. **Zero filler, zero throat-clearing.** Skip openers like *"Great question!"*, *"Certainly!"*, *"In today's fast-paced landscape"*, and skip closing fluff like *"I hope this helps! Let me know if you need anything else!"*. <!-- slop-check: ignore -->
3. **Plain claims over inflated adjectives.** Replace hype (*pivotal, transformative, seamless, robust, game-changer*) with concrete specifics (numbers, dates, owner, outcome). <!-- slop-check: ignore -->
4. **Verify before asserting.** Never invent figures, quotes, or dates. If a detail is missing from the source material, mark it clearly as `[verify]` or state plainly what is missing and stop.
5. **Respect rhythm and human voice.** Avoid robotic uniformity where every sentence has the exact same length and structure. Vary short punchy sentences with medium explanatory ones.

---

## Workflow 1: Draft Clean From Scratch

When drafting an email, memo, executive update, or document:

1. **Lead with the point.** Put the decision, answer, or ask in the first 1–2 sentences.
2. **Structure for scanning.** Use short paragraphs (2–4 lines max) or tight bullets only where parallel items exist.
3. **Cut 20% before sending.** Re-read your draft and remove every word that adds decoration without meaning.

---

## Workflow 2: De-Slop & Tighten an Existing Draft

When asked to edit, tighten, humanize, or de-AI a piece of text:

1. **Scan for tells.** Check the draft against [references/slop-patterns.md](./references/slop-patterns.md).
   - *Optional CLI check:* If terminal access is available, run [scripts/slop_check.py](./scripts/slop_check.py) on the file or via stdin:
     ```bash
     python3 scripts/slop_check.py <draft-file>
     ```
2. **Rewrite directly in the user's target tone** (executive brief, casual teammate note, customer email, technical doc) while preserving every factual detail and intended nuance.
3. **Do a final "read aloud" check.** Ask: *"Would a real person say this sentence out loud to a smart colleague?"* Fix any stiff phrasing that fails that test.
4. **Present the result cleanly.** Show the tightened rewrite first, followed by at most 2–3 short bullets noting the biggest fixes (skip the commentary if the user only asked for the final text).

---

## Workflow 3: Match a User's Voice (Voice Calibration)

If the user shares a sample of their own writing (an email, memo, or doc):

1. Observe 4 traits before writing:
   - Typical sentence length (short/direct vs. conversational/flowing)
   - Formality level and word choice (never upgrade casual plain words into jargon)
   - Opening/closing habits (how they greet, transition, and sign off)
   - Formatting preference (prose paragraphs vs. concise bullets)
2. Apply those exact traits consistently without caricaturing them.

---

## Anti-Patterns to Avoid

- Do not restate the user's prompt back to them before answering.
- Do not summarize at the end what you already stated clearly two paragraphs above.
- Do not add fake enthusiasm, exclamation marks in formal memos, or dramatic contrasts (*"It's not just X—it's Y"*).
- Do not sacrifice accuracy or soften bad news just to sound polite; be clear, direct, and constructive.
