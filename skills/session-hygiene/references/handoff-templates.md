# Handoff, State Doc & Memory Templates

Fill in these templates with real details from the current conversation so the user can copy-paste in one step.

---

## 1. Briefcase Handoff (Starting a Fresh Chat)

Keep under 15 lines. Omit empty sections.

```markdown
### Continuing Task: <Short 3–6 Word Title>

**Goal:** <One sentence describing the final outcome.>

**Decisions already made:**
- <Key decision 1>
- <Key decision 2>

**Current state & key references:**
- <What is done, plus exact file names, doc titles, or links>

**Preferences & constraints:**
- <Tone, format, audience, or hard boundaries to keep>

**Exact next step:** <The single next thing to do first.>
```

---

## 2. Living State Doc (For Multi-Day Projects)

Save as `PROJECT-STATUS.md` (or upload to your workspace / project knowledge files) so every fresh chat reads current state without replaying old transcripts.

```markdown
# <Project Name> — Live Status

**Objective:** <One sentence>
**Current Phase:** <Where things stand today>

## Verified Facts (Re-check live if stale)
- <Fact + where it lives>

## Active Decisions
- <Decision + brief why>

## Open Items (Priority Order)
1. <Next concrete item>
2. <Following item>

## Do Not Touch / Constraints
- <Protected files, policies, or boundaries>
```

---

## 3. Focused Compact / Compress Command

- **Codex CLI / Claude Code / Antigravity:**
  ```text
  /compact Keep: <final decisions, current state, active files, exact next step>. Drop: <abandoned drafts, failed retries, side questions>.
  ```
- **Hermes Agent:**
  ```text
  /compress focus <active topic, final decisions, and exact next step>
  ```
- **ChatGPT / Claude (Web & Desktop):**
  Provide Template 1 (**Briefcase Handoff**) and tell the user: *"Click **New Chat** (inside the same Project if you use one) and paste the Briefcase as message #1."*

---

## 4. 2-Strike Reset Prompt (When Stuck in a Loop)

Use when two corrections in the same chat still missed the mark:

```markdown
Starting fresh on this task.

**What I need:** <1–2 plain sentences>
**Must include / follow:**
- <Constraint 1>
- <Constraint 2>
**Avoid:** <The specific mistake from the earlier attempt>
```

---

## 5. Second-Desk Cold Review Prompt (High-Stakes Check)

Paste into a **brand-new chat** alongside the finished draft:

```text
Review this finished draft with fresh eyes. You did not write it.
Flag only: (1) factual or logical gaps, (2) unclear or bloated phrasing, and (3) anything that contradicts my stated goal (<goal>). Keep feedback concise and prioritized.
```

---

## 6. Goal Finish-Line Spec (Before `/goal`)

```text
Objective: <Clear outcome>
Done looks like:
1. <Verifiable condition 1>
2. <Verifiable condition 2>
3. <Verifiable condition 3>
Constraints: <Style, budget, or things NOT to change>
```

---

## 7. Permanent Memory Card (Keep vs. Prune)

Only save rules that stay true across **future** chats. Never save completed-task logs or one-off dates.

```markdown
**Rule Name:** <Short label>
**When it applies:** <Trigger situation>
**Instruction:**
- <Clear, reusable preference or workflow step>
```
