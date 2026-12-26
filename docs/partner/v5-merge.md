# Partner Core v5 lifecycle merge guide

**Branch** `feature/v5-lifecycle` · **Starting revision** `5680733` · **Status** work in progress

This snapshot preserves the lifecycle work separately while v4 is reviewed. The base revision identifies the checkout used for development. It does not certify v4 completion.

## Before integration

1. Obtain v4 sign-off and record the accepted main revision. Check the recurring milestone import and TIP scope mismatch from the rescore. Confirm the security regression suite runs reliably in CI.
2. Confirm the branch contains all later lifecycle changes you want. Review source, mirrors, packaging, dashboard status, tests and CI changes. Keep live data and installed skills outside this rehearsal.
3. Run from the repository root on a clean, updated local main. Use a new integration worktree to preserve both original branches.

~~~sh
git status --short --branch
git log --oneline main..feature/v5-lifecycle
git diff --stat main...feature/v5-lifecycle
git worktree add -b review/v5-lifecycle ../agent-skills-v5-review main
cd ../agent-skills-v5-review
git merge --no-ff --no-commit feature/v5-lifecycle
~~~

If conflicts occur, resolve the categorized source first. Retain the accepted v4 fixes. Regenerate the skill mirror with `npm run sync` only after checking for unrelated local changes. Review and stage the resolved files, including generated mirrors. To abandon a pending merge use `git merge --abort` in the review worktree.

## Verify the proposed merge

Use Python 3.10+ and Node with npm. These commands assume a POSIX shell. Run the HTTP regression tests on a host that permits a temporary loopback listener.

~~~sh
review_env=$(mktemp -d)
python3 -m venv "$review_env/venv"
. "$review_env/venv/bin/activate"
python3 -m pip install '.[tmp]'
npm test
node --check engineering/collaboration/trustable-managing-partner/templates/assets/tmp_ui.js
git diff --cached --check
git diff --cached --stat
mkdir "$review_env/home"
HOME="$review_env/home" PARTNER_GLOBAL_DIR="" partner --json status
HOME="$review_env/home" PARTNER_GLOBAL_DIR="" partner install tip
~~~

The last command previews installation. Verify it makes no changes. Review both partner installation orders, rollback after an interrupted upgrade, refusal to overwrite unmanaged skills, restore into an empty destination, schedule opt-in and the read-only dashboard panel. Use disposable fixtures. The migration rehearsal checks an isolated project database. It does not authorize live cutover, cross-store reconciliation or a production upgrade.

## Accept or hold

Record the exact tested revisions, outcomes and unresolved risks. Stop if required checks fail or if main has changed since testing. With human approval, commit the pending merge in the review worktree. Return to the original clean checkout and fast-forward only if main is still the accepted base.

~~~sh
git commit -m "Merge reviewed Partner Core v5 lifecycle"
cd ../agent-skills
git switch main
git merge --ff-only review/v5-lifecycle
~~~

If branch protection requires a pull request, submit the tested review branch through the usual approval process instead. Retain the feature branch until the release is accepted. Publishing, installing on a real device and migrating data require separate decisions.

If a merged change must be reversed, review a revert of the merge commit with main as parent 1 on a separate branch. A Git revert cannot restore databases or installed packages. Preserve any later writes before attempting recovery.
