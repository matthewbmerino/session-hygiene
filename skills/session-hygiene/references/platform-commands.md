# Platform Command Reference

Use this reference to translate every maintenance action into the **exact command or button** for the user's tool. Never recommend a slash command that does not exist on their platform.

## Platform Detection Clues

- **Hermes Agent (`hermes`):** CLI/TUI or gateway chat (Telegram/Discord/Slack). Uses `/compress` (not `/compact`), `/new`, `/clear`, `/reset`, `/plan`, `/goal`, `/learn`, `/memory`, `/cron`, `/loop`.
- **Antigravity (`antigravity`):** Google Antigravity app/IDE. Uses New Conversation button, `/compact`, `/plan`, `/grill-me`, `/goal`, `/swarm`, `/teamwork`, `/learn`, `/schedule`, `/boost`.
- **OpenAI Codex CLI (`codex`):** Terminal or IDE CLI (`codex`). Supports `/new`, `/clear`, `/compact`, `/plan`, `/agents`, `/memories`, `/init` (`AGENTS.md`), and `$CODEX_HOME/skills/` or `.agents/skills/`.
- **ChatGPT (`chatgpt`):** Browser or desktop chat UI (Web, Desktop, Team, Enterprise). No terminal slash commands; uses **New Chat**, **Projects**, **Custom Instructions**, **Saved Memory**, and **Scheduled Tasks**.
- **Claude Web / Desktop / Enterprise (`claude`):** Browser or desktop chat UI, possibly using Projects or uploaded skills. Uses **New Chat**, **Project Instructions**, and **Memory**.
- **Claude Code (`claude-code`):** Terminal or IDE CLI (`claude`). Supports `/clear`, `/compact`, `/plan`, `/memory`, `/agents`.
- **Generic / Unknown (`generic`):** Explain the action in plain English and ask which tool they are using if they want exact commands.

---

## Action Translation Matrix

### CLI & Agent Runtimes

| Maintenance Action | Hermes Agent | Antigravity | OpenAI Codex CLI | Claude Code |
| :--- | :--- | :--- | :--- | :--- |
| **Start fresh** | `/new` (or `/clear`, `/reset`) | Start a **New Conversation** | `/new` (or `/clear`) | `/clear` (or `/reset`) |
| **Shrink & keep summary** | `/compress` or `/compress focus <topic>` | `/compact` | `/compact` | `/compact [focus]` |
| **Plan before acting** | `/plan` | `/plan` or `/grill-me` | `/plan` | `/plan` (or `Shift+Tab`) |
| **Run until clearly done** | `/goal` | `/goal` | Clear "Done looks like..." checklist + verify loop | Clear "Done looks like..." checklist + verify loop |
| **Split work across a team** | Subagent delegation (or `/moa`) | `/swarm` or `/teamwork` | Multi-agent / subagents (`/agents`) | Agent Teams / subagents (`/agents`) |
| **Save durable rule / workflow** | `/learn` (workflow) or `/memory` (preference) | `/learn` | `AGENTS.md` (`/init`) or `/memories` | `/memory` (updates `CLAUDE.md` / auto-memory) |
| **Automate on a schedule** | `/cron` (recurring) or `/loop` (in-session) | `/schedule` | Scheduled tasks / CI automation | Scheduled hooks / CI automation |

### Browser & Desktop Chat Apps

| Maintenance Action | ChatGPT (Web / Desktop / Team / Enterprise) | Claude (Web / Desktop / Team / Enterprise) |
| :--- | :--- | :--- |
| **Start fresh** | Click **New Chat** | Click **New Chat** |
| **Shrink & keep summary** | Start a **New Chat** with a Briefcase Handoff (inside the same **Project** if used) | Start a **New Chat** with a Briefcase Handoff (inside the same **Project** if used) |
| **Plan before acting** | Ask: *"Give me a short plan and questions before writing anything."* | Ask: *"Give me a short plan and questions before writing anything."* |
| **Run until clearly done** | Give a clear "Done looks like..." checklist and ask it to verify each item | Give a clear "Done looks like..." checklist and ask it to verify each item |
| **Split work across a team** | Run separate focused chats per workstream (in one Project), then merge | Run separate focused chats per workstream (in one Project), then merge |
| **Save durable rule / workflow** | **Project Instructions**, **Custom Instructions**, or **Saved Memory** | **Project Instructions**, **Memory**, or upload a Skill |
| **Automate on a schedule** | **Scheduled Tasks** (where enabled) | External automation / scheduled routines |

---

## Important Platform Nuances

1. **Hermes uses `/compress`, not `/compact`.**
   - `/compress here 2` keeps the last 2 exchanges verbatim while summarizing earlier history.
   - `/compress focus <topic>` prioritizes one active thread.
   - `/new now` skips the confirmation prompt when starting fresh.
2. **Codex CLI uses `AGENTS.md` and `CODEX_HOME`.**
   - `/init` scaffolds `AGENTS.md` for durable repo rules; `/compact` summarizes the current thread; `/new` starts a clean thread in the same terminal session while `/clear` also clears the screen.
3. **Browser/desktop chat apps (ChatGPT & Claude Web) have no `/compact` slash command.**
   - For long chats on the same topic, generate a **Briefcase Handoff** and paste it into a fresh chat inside the same **Project**.
   - Prune stale Saved Memory periodically (in ChatGPT: **Settings → Personalization → Memory**; in Claude: **Settings → Capabilities / Memory**).
4. **Antigravity's `/grill-me` vs `/plan`:**
   - Use `/plan` when you already know the goal and want a step-by-step blueprint.
   - Use `/grill-me` when requirements are fuzzy and you want the AI to interview you first.
5. **Credit / Usage Awareness:**
   - **Normal Chat** = lowest usage.
   - **`/plan`** = small upfront usage that usually *saves* usage by preventing rework.
   - **`/goal` / Deep Research** = medium-to-high usage; only use when "done" is objectively verifiable.
   - **`/swarm` / Agent Teams / multi-agent** = highest usage; reserve for large jobs that genuinely split into parallel tracks.
