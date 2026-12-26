# Partner Core v5 lifecycle

**DEC-038 · Unified lifecycle services** and **DEC-039 · Adaptive execution** record the directions from questions 19 and 19.1. This first increment runs on demand. An optional external scheduler can trigger health checks. Installation starts no service.

Think of an upgrade as renovating an occupied house. Inventory the rooms, verify a recovery copy, rehearse structural changes and let the owner decide when to proceed. Changing the skill code does not move the furniture.

## Try it without changing an installation

From a trusted repository checkout with Python 3.10 or newer, run these commands. Omit the TMP extra for TIP alone.

~~~sh
trial=$(mktemp -d)
python3 -m venv "$trial/venv"
. "$trial/venv/bin/activate"
python3 -m pip install '.[tmp]'
partner --help
partner --json status
partner doctor
partner install tip
partner install tmp
~~~

Use a new private virtual environment path on a shared machine. For a checkout-only preview, use `python3 -m partner_core` in place of `partner`. Both skills can use the same installed Python package. Run TMP's dashboard with that interpreter to see lifecycle inventory. The package version is 5.0.0. The surrounding skill catalog retains its own version.

## Managed installation

The default destination is `~/.agents/skills`. Choose the same skill directory on every command. Use a trusted copy of this repository as the source. The installer checks the manifest's partner identity and required core major, entry files, relevant known stores and TMP's Jinja2 dependency. A hash verifies the copied contents against the local source. It cannot establish publisher identity.

~~~sh
partner --skills ~/.agents/skills install tip --apply
partner --skills ~/.agents/skills install tmp --apply
partner --skills ~/.agents/skills wizard
partner --skills ~/.agents/skills upgrade tmp --source .
partner --skills ~/.agents/skills upgrade tmp --source . --apply
partner --skills ~/.agents/skills rollback tmp --apply
partner --skills ~/.agents/skills uninstall tmp --apply
~~~

- Run a command without `--apply` to preview. The wizard asks for confirmation. Close active skill processes before swapping directories. Existing unmanaged, edited, linked or incompatible directories are left alone. For a separate trial use a fresh `--skills` path. Existing Gemini installations can be inspected with `partner --skills ~/.gemini/config/skills status`.
- The CLI manages **skill files**. Use your Python package manager to upgrade the shared core. The setup wizard does not grant host tools or register projects. Existing skill onboarding remains available.
- Recovery copies live under `~/.agents/partner-core/releases`, keyed by resolved skill root, partner and content digest. Rollback switches to the preceding managed copy, including after uninstall. Uninstall leaves user stores, recovery copies and the shared package intact. No automatic pruning occurs.
- Activation stages files on the destination filesystem and restores the previous directory on a handled rename failure. A process or power failure between renames can leave a missing installation. Check the journal and directory before using rollback. Preserve unexpected directories for manual review.

## Health and optional automation

`status` inventories both skills and available stores. `doctor` adds SQLite quick and foreign-key checks, basic table and version checks, free space and verification of the last default backup per configured store. An absent optional store and an unavailable backup are reported separately. These checks do not certify application-level schema compatibility or cross-store consistency. Nonzero or unknown SQLite user versions block activation for the affected partner until reviewed.

~~~sh
partner schedule --hours 24 --apply
partner --json tick --apply
partner schedule --hours 0 --apply
~~~

The first enabled tick is due immediately. Subsequent calls exit until due. Run tick through an existing user scheduler with the same Python environment, home, skills and project options. Setting zero disables checks. No scheduler is installed. No tick upgrades software, creates snapshots or sends reminders. The interval is per home, so use one consistent target configuration.

The TMP status panel reads only the core major and partner states through `GET /api/lifecycle/status`. No lifecycle write endpoint exists. The existing dashboard needs regeneration to show the new panel. Offline pages offer terminal guidance. TIP can explain the results and prepare a proposal. Keep write authority with the authorized operator. The CLI's confirmation switch records intent and is not a substitute for host permissions.

## Private backup, export and restoration

Choose one store per operation. Stop writers for a coordinated backup of multiple stores. SQLite's backup API includes committed WAL data. Keep snapshots on a private filesystem outside repositories and web roots. They contain **unencrypted private information**. Checksums detect damage and do not authenticate an untrusted source.

| Store | Scope |
|---|---|
| registry | TIP global registry, honoring PARTNER_GLOBAL_DIR |
| projects | TMP projects and milestones |
| conversations | SQLite conversation index and stored content |
| episodes | Project memory, requires an explicit --project directory |

~~~sh
partner backup registry --apply
partner --project . backup episodes --apply
partner export projects --bundle ~/private-projects-export --apply
partner import projects --bundle ~/private-projects-export --destination ~/trial-projects.db --apply
partner restore projects --bundle ~/private-projects-export
partner migrate projects --apply
~~~

Use an unused directory for a new bundle. Backup and export produce the same portable SQLite bundle. Export requires a destination. Default backups use `~/.agents/partner-core/backups`. Keep each bundle's manifest beside the database. The database and manifest are owner-only on POSIX. The archive does not include external conversation files, separate brainstorming Markdown, credentials, profile files or other stores. Back those up separately.

Restore and import verify the bundle and create a new database only at an unused path. Existing databases and SQLite sidecars block replacement. The destination filesystem must support hard links. If a live database already exists, restore to a fresh path first and compare records. Recovering older data over newer work needs a separate reconciliation decision.

**Migration limit.** With managed TMP installed, `migrate projects` stages the existing TMP additive schema initialization on a copy, compares project and milestone counts and checks the result. Its default output is under `~/.agents/partner-core/rehearsals`. It never runs the legacy cross-store importer or promotes a copy. Matching counts alone cannot validate record identity. DEC-036 and DEC-037 still require framework evaluation, SQL migration history, stable legacy mappings, cutover testing and any later PostgreSQL port.

## Verification and audit

Applied operations use a local SQLite lock and append start and outcome events to `~/.agents/partner-core/events.jsonl`. Inspect unmatched starts after interruptions. The journal excludes record content and provides local operational evidence. It has no tamper protection. Preview and inventory reads do not append events.

Run `npm test` from the checkout. The suite uses temporary homes and disposable SQLite fixtures. Run `node --check engineering/collaboration/trustable-managing-partner/templates/assets/tmp_ui.js` to validate browser script syntax.
