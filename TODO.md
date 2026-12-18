# TODO: apexcodexpy

Open maintenance items. Verify before acting.

## Dependencies
- [ ] Other outdated top-level packages: typer 0.29.1->0.29.4.
- [ ] 6 outdated top-level packages in total (`poetry show --outdated --top-level`).

## Quality
- [ ] Size: ~2315 source lines, 15 test files (tracked).

## Repo-specific
- [ ] `ruamel` is imported in `codex/infra/yamler.py` but `ruamel-yaml` is reported as unused and `ruamel` as undeclared by deptry; check the dependency name.

## Baseline (added 2026-12-18)
- [ ] Baseline run: 101 tests pass (1 warning), ruff and mypy clean (36 source files).
