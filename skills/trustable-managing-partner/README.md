# Trustable Managing Partner

A calm, human-friendly workspace manager for **projects** and **disk space** — built so you can start every month and every new year with a clean, fast, organized machine.

## Why This Exists

`/trustable-intelligent-partner` now focuses purely on **human memory and trusted intelligence** (remembering what mattered across `/compact`, keeping honest facts, and following Duty).

**`/trustable-managing-partner`** takes over:
- **Projects:** one clean database (`~/.agents/managing-partner/projects.db`) tracking timelines, milestones, and what winning each project actually means to you.
- **Storage Hygiene:** finding heavy forgotten folders (`vendor/`, `node_modules/` like `npkill`), old AI/browser-agent screenshots and videos (`.gemini`, `.claude`), temp files, duplicate media, and aging heavy files.
- **Visual Clarity:** delegating to the `partner-visualizer` sub-agent to build a single, instant-loading, responsive HTML dashboard using lightweight Chart.js CDN — zero build step, works cleanly on phone, tablet, and desktop.
- **Clean Craft:** delegating to the `clean-code-craftsman` sub-agent for SOLID, clean code with clear Laravel-style human comments on every function.

## Safety First (Always)

Nothing is ever deleted behind your back:
1. **Scan (Dry-Run):** see exact folder sizes, last-modified dates, and categories.
2. **Quarantine (Trash):** approved items move to `~/.agents/managing-partner/trash/<timestamp>/` so you can restore them anytime.
3. **Permanent Delete:** only runs when you explicitly confirm a specific folder.

## Quick Start

```bash
# Migrate projects from legacy ~/.agents/partner/registry.db
python3 ~/.gemini/config/skills/trustable-managing-partner/scripts/projects_db.py migrate

# View your projects
python3 ~/.gemini/config/skills/trustable-managing-partner/scripts/projects_db.py list

# Run a read-only storage scan
python3 ~/.gemini/config/skills/trustable-managing-partner/scripts/storage_scan.py scan --root ~/Projects

# Generate the lightweight HTML/SVG dashboard (includes Storage Analysis)
python3 ~/.gemini/config/skills/trustable-managing-partner/scripts/build_dashboard.py

# Run a dry-run Storage Analysis scan (duplicates, huge files, WizTree folder tree, local profile)
python3 ~/.gemini/config/skills/trustable-managing-partner/scripts/storage_analyzer.py scan

# Start Write Mode server for live previews & safe Trash quarantine
python3 ~/.gemini/config/skills/trustable-managing-partner/scripts/serve_dashboard.py --open
```

### Prefer plain English? Just paste these AI prompts:
- **Scan for duplicates & huge files:** *"Run a dry-run Storage Analysis scan on my Downloads, Pictures, and Videos folders."*
- **Open the visual dashboard:** *"Start the Trustable Managing Partner dashboard and open Storage Analysis."*
- **Check your learned clutter habits:** *"Show me my local Storage Profile hotspots and let me confirm or reset them."*
- **Free space safely:** *"Move the duplicate files I marked as Trash into quarantine (no permanent delete)."*

## Storage Analysis

Open **`storage.html`** (via the **Open Storage Analysis →** button on `dashboard.html`) to review:
- **Cross-OS SCM scan roots** (Linux, macOS, Windows, Android/Termux, and iOS sandboxed guidance).
- **Local Storage Profile** (`share_tier = "private"`, metadata only) — confirm, dismiss, or reset learned clutter habits.
- **Duplicates** (SHA-256 grouped) & **Huge Files** (media filters + size threshold), plus a secondary WizTree-style **Folder Tree**.
- **Lightroom-style workflow:** `K` Keep, `X` Trash, `←`/`→` Navigate, `Space` Side-by-Side Loupe Modal.
- **Dual restrained palettes:** Neutral Darkroom Slate (dark) and Warm Paper / Stone (light).
- **Quarantine safety:** selected files move to `~/.agents/managing-partner/trash/<timestamp>/` with a `manifest.json` (never instant permanent delete).

---

## Join the Mission

**Build AI partners people can actually trust.**

We warmly welcome fellow developers, curious tinkerers, and open-source contributors to join our crew. Help us shape local-first memory, honest agent guardrails, and calm workspace tools — with zero cloud lock-in and zero silent magic.

- **[Developer Onboarding →](./DEVELOPER_GUIDE.md)**
- **[User Guide →](./USER_GUIDE.md)**
- **[GitHub Repository →](https://github.com/charles-prof/agent-skills)**
