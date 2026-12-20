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

# Generate the lightweight HTML/SVG dashboard
python3 ~/.gemini/config/skills/trustable-managing-partner/scripts/build_dashboard.py
```

Open `~/.agents/managing-partner/dashboard.html` in any browser — it loads instantaneously with zero external requests.
