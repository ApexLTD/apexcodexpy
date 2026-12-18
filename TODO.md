# TODO: apexcodexpy

Generated from the 2026-12-18 audit (pytest, ruff, mypy, pip-audit, bandit, vulture, deptry, extended ruff, workflow/Dockerfile checks). Verify before acting; nothing here was changed in the code.

## Security
- [ ] Pattern scan flagged possible secret-like strings at: tests/unit/test_service.py:159 (likely test fixtures; confirm).

## Dependencies
- [ ] Other outdated top-level packages: typer 0.29.1->0.29.4.
- [ ] 6 outdated top-level packages in total (`poetry show --outdated --top-level`).

## Quality
- [ ] Size: ~2315 source lines, 15 test files (tracked).

## Repo-specific
- [ ] Workflow findings in the other repos (`permissions: write-all`, outdated action versions) come from codex templates; fix them here once and regenerate everywhere.
- [ ] `ruamel` is imported in `codex/infra/yamler.py` but `ruamel-yaml` is reported as unused and `ruamel` as undeclared by deptry; check the dependency name.
- [ ] ruff extended: `S603` (subprocess call) and `PLR0917`; bandit shows 8 Low only.
- [ ] No other session works in this repo any more (stopped 2026-12-18).

## Baseline (added 2026-12-18)
- [ ] Baseline run: 101 tests pass (1 warning), ruff and mypy clean (36 source files).
- [ ] pip-audit reported 89 known vulnerabilities in 8 installed packages in `.venv`. Mostly dev/poetry tooling; refresh the lockfile and re-scan.
