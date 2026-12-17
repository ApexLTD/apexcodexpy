# Releasing

Releases are on demand. Publishing a GitHub Release tagged `vX.Y.Z` triggers `.github/workflows/package.yml`,
which sets the version from the tag, builds, and publishes to PyPI (secret `PYPI_KEY`). Merging to `main` never
releases. `pyproject.toml` keeps the placeholder `0.0.0`; the tag is the only version source. The first release
this way was `v0.9.0` (it rolled up all earlier 0.x.y automatic patch releases).

**PyPI uploads are permanent: a version can be yanked but never reused. Always get the user's explicit go-ahead
for the exact version and notes before creating the release.**

## Runbook

1. Make sure you are on up-to-date `main` with a clean tree: `git checkout main && git pull`.
2. Find the last release and pick the next version (must be greater than PyPI's latest, semver):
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
   The tag must match `vX.Y.Z` exactly (the workflow rejects anything else before building).
6. Watch the run and verify:
   ```sh
   gh run list --workflow package.yml --limit 1
   gh run watch <run-id> --exit-status
   ```
   then confirm the new version on PyPI with the `curl` command above.

## If it fails

- Failed before "Publish package" (bad tag, build error): nothing reached PyPI. Fix the cause, delete the release and
  tag (`gh release delete vX.Y.Z --cleanup-tag --yes`), then repeat the runbook with the same version.
- Failed at or after publishing, or PyPI already has the version: do not reuse the number. Release the next
  version (e.g. `vX.Y.(Z+1)`) after fixing.
- Branch protection is irrelevant: the workflow never pushes to `main`.
