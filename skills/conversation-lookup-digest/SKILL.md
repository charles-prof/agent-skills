---
name: conversation-lookup-digest
description: >-
  Generate gitignored weekly, monthly, and master overview conversation.md lookup
  archives from Antigravity transcripts and git history using a Human-in-the-Loop
  (HITL) curation gate. Use when a user asks to index, summarize, or build a quick
  lookup archive of past chats, decisions, or project progress.
---

# Conversation Lookup & HITL Digest Skill

Build fast, local, gitignored `docs/conversations/` lookup archives structured by
year (`YYYY/weekly/YYYY-Www.md`, `YYYY/monthly/YYYY-MM.md`) plus a master
`docs/conversations/conversation.md` project overview and human-relevant git stats index.

---

## 🛑 Hard-Gate Rules

1. **Gitignore Before Generation:**
   Ensure `docs/conversations/` is listed in `.gitignore` before writing any conversation digest files so local chat logs and operational details never push to GitHub.
2. **Project-Only Scoping:**
   `ConversationService/ListConversations(projectId=...)` can include unrelated client or side-project conversations started inside the same IDE project container. Always filter to target-project conversations (`--keyword` / `--exclude-prefix`), and never merge all local `~/.gemini/antigravity-cli/brain/` folders when `ListConversations` succeeds.
3. **Accurate Transcript Schema:**
   In Antigravity `transcript.jsonl`, extract user prompts from `source == "USER_EXPLICIT"` and `type == "USER_INPUT"`, and final assistant outcomes from `source == "MODEL"` and `type == "PLANNER_RESPONSE"` where `tool_calls` is absent.
4. **Human-Relevant Git Stats Only:**
   Never use `git log --reverse -n 1` for the first commit (`-n 1` runs before `--reverse`); use `git rev-list --max-parents=0 HEAD`. Exclude vendor/core noise (`node_modules/`, `wp-includes/`, `wp-admin/`) from activity hotspots.
5. **Mandatory HITL Curation Gate:**
   Before writing any weekly or monthly `.md` file, present extracted candidates and ask the user:
   - Summary depth: **3**, **7**, or **15** lines?
   - Include **human-relevant git commit stats**? (`Yes` / `No`)
   - Which extracted items to promote, keep, or drop as **Key Decisions**?

---

## ⚙️ Workflow

1. **Ensure `.gitignore` Protection:**
   Verify `docs/conversations/` is present in `.gitignore`.
2. **Extract Period Candidates:**
   Run:
   ```bash
   python3 scripts/conversation_digest.py extract --period <YYYY-Www|YYYY-MM> --out /tmp/extract.json
   ```
   *(Pass `--keyword <name>` and/or `--exclude-prefix <prefix>` as needed to keep scoping strict.)*
3. **Run HITL Review:**
   Present the prompt count, commit count, and candidate decisions (`[Approved]`, `[Rejected]`, `/plan`, `/grill-me`, `deploy`) to the user via `ask_question` or direct review, collecting summary depth (`3`/`7`/`15`), git stats preference, and curated decisions.
4. **Write Curated Digest & Refresh Master Overview:**
   Save the curated JSON payload and run:
   ```bash
   python3 scripts/conversation_digest.py write --input /tmp/curated.json
   ```
   This writes `docs/conversations/<YYYY>/{weekly,monthly}/<period>.md` and regenerates `docs/conversations/conversation.md`.
5. **Verify Privacy:**
   Run `git status` and confirm `docs/conversations/` is ignored and absent from untracked/staged files.
