# TODO: apexcodexpy

Open maintenance items. Verify before acting.

## Dependencies
- [ ] Other outdated top-level packages: typer 0.29.1->0.29.4.
- [ ] 6 outdated top-level packages in total (`poetry show --outdated --top-level`).

## Quality
- [ ] Size: ~2315 source lines.

## Repo-specific
- [ ] `ruamel` is imported in `codex/infra/yamler.py` but `ruamel-yaml` is reported as unused and `ruamel` as undeclared by deptry; check the dependency name.
- [ ] `deep_merge` (`codex/infra/pyproject.py`) can add blank lines to its in-memory `destination` when tables are out of order (`[tool.x.sub]` before `[tool.x]`), although the docstring says it is never modified; no data changes.
- [ ] A non-UTF-8 `pyproject.toml` makes `codex sync` end in a traceback in a project with a `Dockerfile`, from the `[tool.codex]` read in `codex/infra/settings.py`. It also hides the clean failure that the PyProject step reports.

## Baseline (added 2026-12-18)
- [x] Baseline run 2026-12-18: lint and unit tests pass. Counts are not recorded here; run `codex test unit --ai`.
