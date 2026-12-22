---
trigger: model_decision
description: "Invariants for conversation lookup digests: gitignore first, project-only scoping, accurate transcript schema, clean git stats, and HITL curation gate."
---

# Conversation Lookup Digest Invariants

- **Gitignore First:** Ensure `docs/conversations/` is in `.gitignore` before writing any digest files.
- **Project-Only Scoping:** Filter transcripts strictly to the target project (`--keyword` / `--exclude-prefix`); never merge unrelated conversations.
- **Accurate Transcript Schema:** Extract user prompts (`source == "USER_EXPLICIT"`, `type == "USER_INPUT"`) and final assistant outcomes (`source == "MODEL"`, `type == "PLANNER_RESPONSE"`, no `tool_calls`).
- **Human-Relevant Git Stats Only:** Use `git rev-list --max-parents=0 HEAD` for first commit (never `git log --reverse -n 1`), and exclude `node_modules/`, `wp-includes/`, and `wp-admin/`.
- **HITL Curation Gate:** Confirm summary depth (3/7/15 lines), git stats inclusion, and Key Decisions before writing digest markdown files.
