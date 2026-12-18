# Platform Command Reference

Use this reference to translate every maintenance action into the **exact command or button** for the user's tool. Never recommend a slash command that does not exist on their platform.

## Platform Detection Clues

- **Claude Web / Desktop / Enterprise (`claude`):** User is in a browser or desktop chat UI, possibly using Projects or uploaded skills. No terminal slash commands; uses UI buttons (**New Chat**, **Project Instructions**, **Memory**).
- **Claude Code (`claude-code`):** Terminal or IDE CLI (`claude`). Supports `/clear`, `/compact`, `/plan`, `/memory`, `/agents`.
- **Hermes Agent (`hermes`):** CLI/TUI or gateway chat (Telegram/Discord/Slack). Uses `/compress` (not `/compact`), `/new`, `/clear`, `/reset`, `/plan`, `/goal`, `/learn`, `/memory`, `/cron`, `/loop`.
- **Antigravity (`antigravity`):** Google Antigravity app/IDE. Uses New Conversation button, `/compact`, `/plan`, `/grill-me`, `/goal`, `/swarm`, `/teamwork`, `/learn`, `/schedule`, `/boost`.
- **Generic / Unknown (`generic`):** Explain the action in plain English and ask which tool they are using if they want exact commands.

---

## Action Translation Matrix

| Maintenance Action | Claude (Web / Enterprise) | Claude Code | Hermes Agent | Antigravity |
| :--- | :--- | :--- | :--- | :--- |
| **Start fresh** | Click **New Chat** | `/clear` (or `/reset`) | `/new` (or `/clear`, `/reset`) | Start a **New Conversation** |
| **Shrink & keep summary** | Start a **New Chat** with a Briefcase Handoff (no manual `/compact` button) | `/compact [focus]` | `/compress` or `/compress focus <topic>` | `/compact` |
| **Plan before acting** | Ask: *"Give me a short plan and questions before writing anything."* | `/plan` (or `Shift+Tab`) | `/plan` | `/plan` or `/grill-me` |
| **Run until clearly done** | Give a clear "Done looks like..." checklist and ask it to verify each item | Give an explicit acceptance checklist + verify loop | `/goal` | `/goal` |
| **Split work across a team** | Run separate focused chats per workstream, then merge | Agent Teams / subagents (`/agents`) | Subagent delegation (or `/moa`) | `/swarm` or `/teamwork` |
| **Save durable rule / workflow** | **Project Instructions**, **Memory**, or upload a Skill | `/memory` (updates `CLAUDE.md` / auto-memory) | `/learn` (workflow) or `/memory` (preference) | `/learn` |
| **Automate on a schedule** | External automation / scheduled routines | Scheduled hooks / CI automation | `/cron` (recurring) or `/loop` (in-session interval) | `/schedule` |

---

## Important Platform Nuances

1. **Hermes uses `/compress`, not `/compact`.**
   - `/compress here 2` keeps the last 2 exchanges verbatim while summarizing earlier history.
   - `/compress focus <topic>` prioritizes one active thread.
   - `/new now` skips the confirmation prompt when starting fresh.
2. **Claude Web / Enterprise has no `/compact` slash command.**
   - For long Claude Web chats on the same topic, the cleanest equivalent to compacting is generating a **Briefcase Handoff** and pasting it into a fresh chat inside the same **Project**.
3. **Antigravity's `/grill-me` vs `/plan`:**
   - Use `/plan` when you already know the goal and want a step-by-step blueprint.
   - Use `/grill-me` when requirements are fuzzy and you want the AI to interview you first.
4. **Credit / Usage Awareness:**
   - **Normal Chat** = lowest usage.
   - **`/plan`** = small upfront usage that usually *saves* usage by preventing rework.
   - **`/goal`** = medium-to-high usage; only use when "done" is objectively verifiable.
   - **`/swarm` / Agent Teams** = highest usage; reserve for large jobs that genuinely split into parallel tracks.
