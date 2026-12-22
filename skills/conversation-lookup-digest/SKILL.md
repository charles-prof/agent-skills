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

## Invariants

Follow `.agents/rules/conversation-lookup-digest.md` for all digest invariants (gitignore first, project-only scoping, accurate transcript schema, clean git stats, and HITL curation gate).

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
