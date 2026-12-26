# Agent & Developer Guardrails (`AGENTS.md`)

Repo-wide invariants for **`charles-prof/agent-skills`**.

For TIP, TMP and Partner Core version planning, use [the partner version plan](docs/partner/VERSION-PLAN.md) as the single source of truth for scope and release status.

## 1. Repository Layout (Source vs. Synced Mirror)

- **Category source folders** (`cms/`, `content/`, `design/`, `engineering/`, `research/`, `workflow/`) are the source of truth for categorized skills.
- **`skills/`** is the flattened mirror synced by `scripts/sync_skills.py` (`npm run sync`).

## 2. Rule vs. Skill Separation

- Follow `.agents/rules/rule-vs-skill.md`:
  - **Rules** (`.agents/rules/*.md`, `AGENTS.md`): short constraints & invariants.
  - **Skills** (`SKILL.md`): multi-step workflows, procedures, and scripts.

## 3. Honesty & Verification

- Read surrounding files before editing or making claims — never rely on a bare `grep`.
- Run `npm run verify` (and syntax checks on modified scripts) before claiming a skill is ready.
- Never commit API keys, tokens, FTP credentials, or private local user profiles (`share_tier=private`).
