# Developer Onboarding — Agent Skills

Welcome! If you're reading this, you care about making AI agents more honest, useful, and respectful of human attention. Here's how our repo is wired so you can ship your first PR in minutes.

## Core Principles
1. **Local-first, zero required cloud:** Everything works with Python stdlib + SQLite. No external graph DBs or paid APIs required.
2. **Fail-closed & honest:** Check permissions before delegating, keep `share_tier=private` for personal/profile data, and never delete files silently.
3. **Human-friendly copy:** Pair CLI commands with plain-English AI prompts in every README.

## Repo Layout
- `skills/trustable-intelligent-partner/scripts/`
  - `recall.py` — Boot recall (profile block + project anchor + pinned episodes)
  - `remember.py` — Save high-salience wins, scars, and working-style rules
  - `user_profile.py` — Local Supermemory-style `static` + `dynamic` profile (`show`, `add`, `suggest`, `remove`, `render-boot`)
- `skills/trustable-managing-partner/`
  - `scripts/storage_analyzer.py` — Cross-OS scan roots, SHA-256 duplicates, huge files, WizTree tree, `manifest.json` quarantine
  - `scripts/storage_profile.py` — Private metadata-only clutter habits
  - `templates/storage.html` — Lightroom-style Storage Analysis UI (dark/light)

## Run the Tests Before Sending a PR
- **Unit, Smoke, Load, E2E** on `user_profile.py` and `recall.py --boot` run in isolated temp directories — zero side effects on your real `~/.agents/` folder.
- Confirm `git status -s` stays clean of `__pycache__/` and secrets before pushing.

## Good First Contributions
- Add new OS/shell detection tips (Windows PowerShell, macOS zsh, Termux).
- Improve plain-English UX copy or keyboard shortcuts in `storage.html`.
- Add unit tests for edge cases in `storage_analyzer.py` or `user_profile.py`.

## Local Storage Profile & Re-Strategize Loop (`v4 alpha`)

`storage_profile.py` turns vague `Confirm / ×` chips into a measurable feedback loop:

1. **Accept (`confirm`/`accept`)**: Marks an inferred habit as accurate.
2. **Dispute (`dismiss`/`dispute`)**: Flags a noisy or inaccurate observation (for example, `dominant-media-type` skewed by `dist/` or `wp-includes/`).
3. **Feedback Score**: `compute_feedback_score()` tracks `accepted`, `disputed`, `accuracy_pct`, and `strategy_state`:
   - `observing` (`0` votes)
   - `calibrated` (`>= 75%` accuracy)
   - `re_strategize` (`< 75%` accuracy)
4. **Re-Strategize Loop**: When traits are disputed, `strategy_recommendations` emits concrete scan adjustments (exclude `dist/`/`build/`/`wp-includes/`, switch to folder-level `npkill`-style sweeps, or re-rank clutter hotspots).

Everything remains 100% local with `share_tier = "private"`.
