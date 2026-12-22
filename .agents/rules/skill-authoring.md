---
trigger: glob
globs: "**/SKILL.md, **/agent.md"
description: "Quality invariants for authoring or reviewing SKILL.md and agent.md files."
---

# Skill & Agent Authoring Invariants

- Every `SKILL.md` must have clear YAML frontmatter (`name`, `description`) describing **when** to invoke it as a workflow.
- Focus the body on ordered steps, concrete scripts/templates, and verification checks — keep standalone invariants minimal or link to `.agents/rules/`.
- Keep CLI command examples short and shell-safe (avoid long wrapped `&&` chains).
- Never embed raw credentials, personal paths that leak private data, or fabricated metrics.
- Before claiming a skill update is complete, run syntax/verification checks (`npm run verify` when syncing).
