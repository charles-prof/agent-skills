# Memory Backend Selection & Adapters

During onboarding, ask the user about their background (tech comfort, study/work context, and whether they prefer zero-setup local files or hosted cloud sync) before recommending a backend. Then save their choice to `~/.agents/partner/backend.json` via `init_partner.py --backend <choice>`.

## How to Explain the 3 Choices Clearly

| Backend | Best Fit (Purpose, Personality & Taste) | Trade-off |
| :--- | :--- | :--- |
| **`sqlite` (Default)** | Zero-setup, offline-first, fast FTS5 + readable Markdown logs. Great for solo devs, students, and privacy-focused builders who want no cloud bills or Docker setup. | Single-machine local storage unless you back up `~/.agents/partner/`. |
| **`postgres` (pgvector)** | Teams or multi-device developers who already run Postgres/Supabase and want SQL + semantic vector search across shared workspaces. | Requires a running Postgres instance and `pgvector` extension. |
| **`pinecone`** | High-volume multi-tenant or cross-device semantic search when you already have a Pinecone API key and index. | External cloud dependency + API key management. |

## Alignment with `agent-memory-systems`

When the user selects `postgres` or `pinecone`:
1. Follow `agent-memory-systems` tenant-scoped rules: bind every record to `project_slug` and `share_tier` (`private` vs `mentor-safe`).
2. Never store `personal_motivation` or `social_reward` in a shared/team cloud index without explicit `share_tier = 'mentor-safe'` consent.
3. Keep `episodes.db` + monthly `.agents/memory/episodes/YYYY-MM.md` as the fast local fallback so `/compact` recovery never fails offline.
