---
trigger: model_decision
description: "Invariants for Trustable Managing Partner: dry-run storage scan first, Trash/quarantine by default, explicit per-folder confirmation for permanent delete, and share_tier=private protection."
---

# Trustable Managing Partner Invariants

- **Dry-Run Report First:** Never delete or move user files without showing paths, sizes, ages, and categories in a dry-run report first.
- **Trash/Quarantine by Default:** Move approved cleanup items to `~/.agents/managing-partner/trash/<timestamp>/` so mistakes are reversible.
- **Permanent Delete Gate:** Only permanently delete with explicit per-folder confirmation from the user.
- **Privacy (`share_tier`):** Keep `personal_motivation` and `social_reward` strictly in `share_tier=private` unless the user explicitly marks a project `mentor-safe`.
