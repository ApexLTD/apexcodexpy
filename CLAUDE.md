# CLAUDE.md

ApexCodexPy (`codex` CLI): syncs a project's `pyproject.toml` with a standard ruff/mypy configuration without
destroying comments (uses `tomlkit`), runs the lint/fix/test toolchain, and generates GitHub workflows.

## Commands

- Run tests: `.venv/Scripts/python -m pytest -q` (testpaths: `tests/unit`)
- CLI: `codex update [--dry-run]`, `codex lint [--silent|--ci]`, `codex fix`, `codex test unit|behaviour --ci`
- Dev env: Poetry, Python >=3.11, `.venv` in the repo root (Windows: `.venv/Scripts/`)

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full architecture map (read it before changing code).
Note the README is stale: `codex update` is `poetry update`; standards sync is `codex sync`.

## Layout

- `codex/runner.py`: CLI entry point (`codex.runner:cli`)
- `codex/infra/service.py`, `program.py`: `PyCodex` class and tasks that tie everything together
- `codex/infra/tools.py`: wrappers around external tools (ruff, mypy, deptry, pyproject-fmt)
- `codex/infra/pyproject.py`: non-destructive TOML deep merge and the standards (`get_standards()`)
- `codex/infra/reporters.py`, `result.py`, `typer/`: output, results, CLI wiring
- `codex/infra/workflows/` and `yamler.py`: generate `.github/workflows/*` (ruamel-yaml)
- `setup/action.yml`: composite GitHub Action used by the generated CI workflows
- `tests/`: `unit/`, `integration/`, `features/` (behave). Currently only placeholder sample tests.

## Conventions and gotchas

- Strict mypy and a long ruff rule list apply to this repo itself (see `pyproject.toml`). Run `codex lint` before PRs.
- `.github/workflows/*.yml` are auto-generated ("Do not edit manually"). Change the generators in
  `codex/infra/workflows/`, not the output files.
- CI (PRs to `main`): `codex lint --ci` -> `codex test unit --ci` -> `codex test behaviour --ci`.
- Releases are automatic: every push to `main` runs `.github/workflows/package.yml`, which bumps the patch version
  (`poetry version patch`), builds, publishes to PyPI, and commits "Bump Version" back to `main`. That is why each
  merged PR is followed by a "Bump Version" commit. Never bump the version or publish manually; for a minor/major
  bump, change the version in the PR deliberately. Pushes touching only `*.md`, `LICENSE` or
  `.github/dependabot.yml` are skipped via `paths-ignore` (a push that also touches other files still releases;
  `[skip ci]` in the squash commit message also skips it). Pull again after merging to pick up the bump commit.
- Adding a tool: create a Task implementation, add its config to `get_standards()`, register it in `PyCodex`,
  add a CLI command.
- Architecture: Task protocol (runs tools, reports results), Device protocol (output sink for reporter),
  Reporter (standard output format).

## State at last scan (v0.8.6)

Clean `main`; the single placeholder unit test passes. Test coverage is essentially empty, so new work
should add real tests under `tests/unit`.

## Workflow rules

- Never commit directly to `main`: create a branch first, then open a PR (CI runs on PRs to `main`).
- `README.md` is stale (see ARCHITECTURE.md "Gotchas"); update it when touching CLI commands.
