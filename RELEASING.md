# Releasing

Releases are on demand. Publishing a GitHub Release tagged `vX.Y.Z` triggers `.github/workflows/package.yml`,
which runs the pull request checks on the tag, sets the version from the tag, builds, and publishes to PyPI with
[trusted publishing](https://docs.pypi.org/trusted-publishers/) (no stored token). Nothing is published when a check
fails or the tagged commit is not on `main`. Merging to `main` never
releases. `pyproject.toml` keeps the placeholder `0.0.0`; the tag is the only version source. The first release
this way was `v0.9.0` (it rolled up all earlier 0.x.y automatic patch releases).

The same flow is the standard for every Apex library: `codex sync` generates `package.yml` for a project with a
`pyproject.toml` and no `Dockerfile`, and it uses uv. In another
library, read `apexcodexpy` as that package's name (including the PyPI URL in the commands below).

**PyPI uploads are permanent: a version can be yanked but never reused. Always get the user's explicit go-ahead
for the exact version and notes before creating the release.**

## One-time setup

For each library, a maintainer does this once, before its first release with this workflow:

1. On PyPI, in the project's "Publishing" settings, add a GitHub trusted publisher: the repository's owner and name,
   workflow `package.yml`, environment `pypi`. Without it the publish job fails.
2. Optional: in the GitHub repository settings, add a required reviewer to the `pypi` environment, so each publish
   waits for an approval.

## Runbook

1. Make sure you are on up-to-date `main` with a clean tree: `git checkout main && git pull`.
2. Find the last release and pick the next version (must be greater than PyPI's latest, semver). Judge the bump by
   the interface users actually touch (CLI commands, options, behaviour of a successful run): fixes and changes that
   only alter what a failing run prints or returns are a **patch** (e.g. 0.9.1 -> 0.9.2); new commands/options are a
   **minor**; anything that breaks a working invocation is a minor in 0.x and must be called out in the notes.
   Internal classes under `codex.infra` are not a public interface:
   ```sh
   gh release list --limit 3
   curl -s https://pypi.org/pypi/apexcodexpy/json | python -c "import sys,json;print(json.load(sys.stdin)['info']['version'])"
   ```
3. Collect what changed since the last tag (`vX.Y.Z`): `git log <last-tag>..main --oneline` (ignore "Bump Version"
   commits from before the switch) or `gh pr list --state merged --search "merged:>=<date>"`. Write notes grouped
   as Highlights / Internals / Release process / Documentation, referencing PR numbers. Save them to a scratch file.
   `gh release create --generate-notes` is an acceptable shortcut when the user does not want hand-written notes.
4. Show the user the version and the notes, and ask for confirmation.
5. Publish:
   ```sh
   gh release create vX.Y.Z --target main --title "X.Y.Z" --notes-file <notes-file>
   ```
   Tag it `vX.Y.Z`. The workflow also accepts a tag without the `v` (for example `9.8.7`), but use `vX.Y.Z` anyway;
   anything else is rejected before building.
6. Watch the run and verify:
   ```sh
   gh run list --workflow package.yml --limit 1
   gh run watch <run-id> --exit-status
   ```
   then confirm the new version on PyPI with the `curl` command above.
7. Nothing to refresh in this repo: `check_code.yml` has no codex version (CI installs the one locked in
   `uv.lock`). Other repos pick the release up by bumping `apexcodexpy` in
   their lock; run `codex sync` there only when the release changed generated output (workflows, the shared
   `CLAUDE.md` block or the `pyproject.toml` standards).

## If it fails

- Failed before "Publish package" (a check, a bad tag, a tag not on `main`, build error): nothing reached PyPI. Fix
  the cause, delete the release and
  tag (`gh release delete vX.Y.Z --cleanup-tag --yes`), then repeat the runbook with the same version.
- "Publish package" failed to obtain a token: nothing reached PyPI. Fix the publisher on PyPI (see the setup above),
  then re-run the failed job.
- Failed at or after publishing otherwise, or PyPI already has the version: do not reuse the number. Release the next
  version (e.g. `vX.Y.(Z+1)`) after fixing.
- Branch protection is irrelevant: the workflow never pushes to `main`.
