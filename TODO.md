# TODO: apexcodexpy

Open maintenance items. Verify before acting.

## Quality
- [ ] Size: ~2315 source lines.

## Repo-specific
- [ ] `deep_merge` (`codex/infra/pyproject.py`) can add blank lines to its in-memory `destination` when tables are out of order (`[tool.x.sub]` before `[tool.x]`), although the docstring says it is never modified; no data changes.
- [ ] A non-UTF-8 `pyproject.toml` makes `codex sync` end in a traceback in a project with a `Dockerfile`, from the `[tool.codex]` read in `codex/infra/settings.py`. It also hides the clean failure that the PyProject step reports.

## Baseline (added 2026-12-18)
- [x] Baseline run 2026-12-18: lint and unit tests pass. Counts are not recorded here; run `codex test unit --ai`.
