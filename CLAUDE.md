# CLAUDE.md

ApexCodexPy (`codex` CLI): `codex fix` syncs a project's `pyproject.toml` with a standard ruff/mypy configuration without
destroying comments (uses `tomlkit`); `codex sync` regenerates the GitHub workflows; it also runs the lint/test toolchain.

## Commands

- Run tests: `.venv/Scripts/python -m pytest -q` (testpaths: `tests/unit`)
- CLI: `codex sync [--force]`, `codex lint [--silent|--ci|--ai]`, `codex fix [--unsafe]`,
  `codex test unit|integration|behaviour [--ci|--ai]`, plus `install`, `lock`, `update` (= `poetry update`), `build`,
  `push`, `amend`, `version`. All take `--path/-p`. `--ai` (or `CODEX_AI=1`) gives compact output for agents and works
  on every command except `version` and `amend`.
- Dev env: Poetry, Python >=3.11, `.venv` in the repo root (Windows: `.venv/Scripts/`)

See [ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full architecture map (read it before changing code).
Note the README is stale: `codex update` is `poetry update`; the `pyproject.toml` standards are synced by `codex fix`, the workflows by `codex sync`.

## Layout

- `codex/runner.py`: CLI entry point (`codex.runner:cli`)
- `codex/infra/service.py`: `Codex` / `CiCodex` facades and `CodexTools` (composes every command's program tree)
- `codex/infra/program.py`: `Command`, `ExternalProgram`, `MultiProgram`, `SequentialProgram`, `BoundedProgram`,
  `LazyExecutable`
- `codex/infra/tools.py`: command builders for external tools (poetry, ruff, mypy, deptry, pytest, pyproject-fmt)
- `codex/infra/pyproject.py`: non-destructive TOML deep merge and the standards (`PyProjectToml.standards`)
- `codex/infra/reporters.py`, `result.py`, `console.py`, `typer/`: output, results, UTF-8 console, CLI wiring
- `codex/infra/workflows/` and `yamler.py`: generate `.github/workflows/*` (ruamel-yaml)
- `codex/infra/claude_md.py` and `standards/claude_block.md`: the shared block `codex sync` keeps in each project's
  `CLAUDE.md` (edit the text in `standards/claude_block.md` and in `docs/standards/CLAUDE-BLOCK.md`; a test keeps them equal)
- `setup/action.yml`: composite GitHub Action used by the generated CI workflows
- `tests/`: `unit/` (real tests), `integration/` and `features/` (behave) are still placeholders.

## Conventions and gotchas

- Strict mypy and a long ruff rule list apply to this repo itself (see `pyproject.toml`). Run `codex lint` before PRs.
- `.github/workflows/*.yml` are auto-generated ("Do not edit manually"). Change the generators in
  `codex/infra/workflows/`, not the output files.
- CI (PRs to `main`): `codex lint --ci` -> `codex test unit --ci` -> `codex test behaviour --ci`.
- Releases are on demand: publishing a GitHub Release (tag `vX.Y.Z`, e.g. `v0.9.0`) runs
  `.github/workflows/package.yml`, which sets the version from the tag, builds and publishes to PyPI. The tag is
  the single source of truth: `pyproject.toml` keeps the placeholder `0.0.0` and is never bumped. Merging to
  `main` does NOT release. Choose the next version yourself (it must be greater than the last one on PyPI);
  never publish by hand. Step-by-step runbook (versioning, notes, verification, failure handling): see
  [RELEASING.md](RELEASING.md); always get the user's explicit OK before publishing, since PyPI is permanent. Local/source installs report `0.0.0` for `codex version`.
- Adding a tool or command: add a `Command` builder in `tools.py`, compose it in `CodexTools` (and a `CiCodex`
  variant if CI needs an install step first), expose it through a `Codex` method and a typer command in
  `typer/root.py` or `testing.py`. Follow the "Composing commands: the rules" in
  [ARCHITECTURE.md](docs/ARCHITECTURE.md): independent checks run in `MultiProgram`, dependent steps in
  `SequentialProgram`, cleanup in `BoundedProgram.teardown`, no side effects while building the tree, exit code =
  first failing step.
- Architecture overview: [ARCHITECTURE.md](docs/ARCHITECTURE.md).
- General engineering standards and a working guide for agents: [docs/standards/README.md](docs/standards/README.md). This repo is public: never put project, client, host or audit specifics in it. Keep the standards current when you change the standards or the workflow generators.

## Testing

`.venv/Scripts/python -m pytest tests/unit -q`. Lint tools: `ruff format`, `ruff check`, `mypy` from `.venv/Scripts`
(set `PYTHONUTF8=1` on Windows). New work should add tests under `tests/unit` (with a regression test for fixes).

## Workflow rules

- Never commit directly to `main`: create a branch first, then open a PR (CI runs on PRs to `main`).
- `README.md` is stale (see docs/ARCHITECTURE.md "Gotchas"); update it when touching CLI commands.

<!-- apex-standards:start (managed by codex sync, do not edit) -->
## Shared rules
- Use `codex` for checks, not raw tools: `codex lint --ai`, `codex test unit --ai`, `codex fix`. Set `PYTHONUTF8=1` on Windows. Lint and tests must pass before you finish; report the real output.
- `.github/workflows/*` are generated ("Do not edit manually"). Change the generator in apexcodexpy, then run `codex sync`. Try `[tool.ruff]`/`[tool.mypy]` changes with `codex fix` on a copy of `pyproject.toml` first.
- Work on a branch, open a PR, squash-merge with the PR number in the subject. Push, open PRs or merge only when the user asks in that message. Update `main` with `git pull --ff-only`.
- Never print or commit `.env` files, tokens, local databases or logs. No machine-specific paths in committed files.
- Add a test with every fix and make sure it can fail. Approval tests end in `.verify()`; approve once, never loop.
- `core` must not import `infra`. Prefer fakes (`tests/doubles.py`, `tests/fake.py`) over mocks. SQL uses parameters, never string-built queries.
- If `.github/workflows/package.yml` publishes on every push to `main`, never bump the version yourself and merge non-releasing PRs with `[skip ci]`. Publishing to a package index is permanent: ask first.
- Details: apexcodexpy `docs/standards/` (`STANDARDS.md`, `AGENT-GUIDE.md`).
<!-- apex-standards:end -->
