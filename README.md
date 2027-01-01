# ApexCodexPy

The Non-Destructive Configuration Steward for Python Projects.

ApexCodexPy is a CLI tool designed to enforce consistent linting and typing standards across multiple projects.
Unlike standard runners, ApexCodexPy synchronizes your pyproject.toml with a "Gold Standard" configuration
without destroying existing project-specific settings or comments.

## 🚀 Purpose

Modern Python development often suffers from "Config Drift"—where different projects slowly diverge in their ruff or mypy settings.
ApexCodexPy solves this by:

### Enforcing Standards

Overwriting critical linting rules with a centralized set of best practices.

### Preserving Context

Using tomlkit to ensure that your handwritten comments and formatting remain intact.

### Idempotent Syncing

Running `codex sync` twice changes nothing the second time: files are only written when they differ from the
standards.

## 📦 Installation & Integration
From PyPI

ApexCodexPy is on PyPI. Add it to your project with [uv](https://docs.astral.sh/uv/):

```sh
uv add --dev apexcodexpy
```

## 🛠 Usage

All commands accept `--path/-p` to target a directory other than the current one.

Run codex as `uv run codex ...`: without an activated `.venv`, plain `codex` starts whatever version is installed
globally.

### uv

A project needs a `uv.lock`; without one the commands fail and say to run `uv lock`. codex does not install uv itself:
have it on the `PATH` (the `setup` action installs it in CI).

| Command | Runs |
|---|---|
| `codex install` | `uv sync --locked` |
| `codex lock` | `uv lock` |
| `codex update` | `uv lock --upgrade`, then `uv sync` |
| lock check in `codex lint` | `uv lock --check` |
| tools of `lint`, `fix`, `test` | `uv run --no-sync` |
| requirements for `build` and integration tests | `uv export --locked`, without dev dependencies |

`codex lint` and `codex test` also run `uv sync --check --frozen`. When the environment differs from
`uv.lock`, every tool still runs, the command fails, and the output says to run `uv sync`. On Windows, run that
yourself when codex is the package to update: it cannot replace the `codex.exe` it runs from.

### 1. Synchronize Configuration

Generate the GitHub workflows (CI checks, Dependabot, and a Docker build workflow when a `Dockerfile` exists) and keep the shared
standards block in `CLAUDE.md` current. A library (no `Dockerfile`) also gets a workflow that publishes it to PyPI when a
GitHub Release is published; see [RELEASING.md](RELEASING.md) for the one-time setup. The block sits between `apex-standards` markers: it is appended when the markers are
missing, `CLAUDE.md` is created when absent, and nothing outside the markers is touched.

It also makes sure `.gitattributes` has the line `* text=auto eol=lf`, so text files are checked out with LF. A missing
file is created; otherwise the line is added at the top, so your own rules further down (such as
`*.bat text eol=crlf`) still win. Files already in the repository are not converted; to do that, commit the change and
run `git add --renormalize .`.

```sh
# Write only what changed
uv run codex sync

# Rewrite everything
uv run codex sync --force
```

It also merges the `pyproject.toml` standards (ruff, mypy, coverage, deptry) when the project has that file; your own
settings stay. `codex fix` merges them too.

### 2. Run Linting & Formatting checks

Runs `uv lock --check`, `ruff format --check`, `deptry`, `ruff check` and `mypy`.

```sh
# Standard run (verbose)
uv run codex lint

# No output (suppress stdout/stderr)
uv run codex lint --silent

# CI mode: installs the locked dependencies first
uv run codex lint --ci
```

### 3. Auto formatting and fixing

Synchronizes the `pyproject.toml` standards, then runs `pyproject-fmt`, `ruff format` and `ruff check --fix`.

```sh
uv run codex fix

# Also apply Ruff's unsafe fixes
uv run codex fix --unsafe

uv run codex fix --silent
```

### 4. Run tests

```sh
uv run codex test unit         # pytest (also the default for plain `codex test`)
uv run codex test integration  # pytest on tests/integration
uv run codex test behaviour    # behave on tests/features

# CI mode, e.g.
uv run codex test unit --ci

# AI mode: compact plain output for AI agents (see below)
uv run codex test unit --ai
```

### 5. Build and check the image

```sh
uv run codex build --tag my-project:latest

# Start the image and check that it serves /openapi.json on port 8000
uv run codex smoke --tag my-project:latest
```

`smoke` starts the image with its own command and waits up to 60 seconds for a 200. If there is none, it prints the
container's last 50 log lines and fails. A service must start without external systems for this; fake values it needs go
into `.github/smoke.env` (never real settings).

The generated build workflow runs it between building and pushing the image, so an image that does not start is not
pushed. To leave the step out, set this in `pyproject.toml` and run `codex sync`:

```toml
[tool.codex]
smoke = false
```

### AI mode (`--ai`)

`--ai` (or `CODEX_AI=1`) is an output-only flag for non-human callers such as AI agents. It has no side effects,
combines with `--ci`, and never changes exit codes. Supported by every command that runs
tools: `sync`, `install`, `lock`, `update`, `lint`, `fix`, `test ...`, `build`, `smoke` and `push` (not `version` or
`amend`).

```sh
uv run codex lint --ai
CODEX_AI=1 uv run codex test unit
```

Output contract:

- one plain line per step: `PASS <name>`, `FAIL <name>` or `SKIP <name>` (no emoji, no colour);
- the tool output of failed steps only (nothing for passed or skipped steps), with paths relative to the working
  directory where possible;
- exactly one final line: `RESULT: PASS` or `RESULT: FAIL (<n> failed, <m> skipped)`.

The tools run with compact flags (e.g. `ruff check --output-format=concise`, `mypy --no-pretty --no-error-summary`,
`pytest -q --tb=short --no-header --disable-warnings` without coverage or `--last-failed`).

### 5. Dependencies

```sh
uv run codex install  # uv sync --locked
uv run codex lock     # uv lock
uv run codex update   # uv lock --upgrade and uv sync
```

### 6. Docker

```sh
uv run codex build --tag my-project:latest
uv run codex push --tag latest --organization my-org --actor my-user --token "$GITHUB_TOKEN"
```

### 7. Other

```sh
uv run codex version  # show the installed codex version
uv run codex amend    # amend the last git commit without changing its message
```

## 🧩 Standards Enforced

ApexCodexPy enforces a strict `ruff.lint.select` list, merged into your own selection:

| Name                    | Code |
|-------------------------|------|
| flake8-builtins         | A    |
| flake8-unused-arguments | ARG  |
| flake8-bugbear          | B    |
| flake8-comprehensions   | C4   |
| flake8-datetimez        | DTZ  |
| pycodestyle (Errors)    | E    |
| pyflakes                | F    |
| flake8-boolean-trap     | FBT  |
| flynt                   | FLY  |
| refurb                  | FURB |
| isort                   | I    |
| flake8-logging          | LOG  |
| pep8-naming             | N    |
| perflint                | PERF |
| pygrep-hooks            | PGH  |
| flake8-pie              | PIE  |
| pylint                  | PL   |
| flake8-pytest-style     | PT   |
| flake8-use-pathlib      | PTH  |
| flake8-pyi              | PYI  |
| flake8-return           | RET  |
| flake8-raise            | RSE  |
| ruff-specific rules     | RUF  |
| flake8-simplify         | SIM  |
| flake8-self             | SLF  |
| flake8-print            | T20  |
| flake8-type-checking    | TCH  |
| tryceratops             | TRY  |
| pyupgrade               | UP   |
| pycodestyle (Warnings)  | W    |

Ignored: `PLR2004`, `TRY003`.

It also enforces `mypy.strict = true`, coverage settings and `deptry` configuration.

**Missing modules:** `mypy` reports an import of a module that is not installed. An installed package without type
information stays silent (`disable_error_code = ["import-untyped"]`; the older `ignore_missing_imports` setting is
removed). When `codex lint` reports a missing module (`import-not-found`), either install and declare the dependency
that provides it, or fix the import if the module was renamed, moved or never existed. One limit: for some well-known
packages that have separate stub packages (such as `requests` or `PyYAML`), `mypy` stays silent even when they are not
installed; `deptry` still reports one that is not declared.

**Comments:** `tomlkit` keeps your comments and formatting, including inside tables that receive standards (such as
`[tool.ruff]`). For unusual layouts that `tomlkit` cannot edit in place without risk (for example dotted keys),
the merge falls back to a safe rewrite of the affected tables, which can drop comments inside them.

## 👨‍💻 For Developers: How it Works

Non-Destructive Merge

The core logic resides in a functional deep_merge. It takes the project's current TOML and the ApexCodexPy standards,
returns a new configuration, and preserves all tomlkit item metadata (inline comments).

### Architecture

- `Command` builds a command line, `ExternalProgram` runs it and returns a result.
- `MultiProgram` runs independent steps and reports all of them; `SequentialProgram` stops at the first failure and
  reports the remaining steps as skipped; `BoundedProgram` adds setup and a teardown that always runs.
- `ProgramResult` / `ComboResult` carry the outcome (the exit code is that of the first failing step); a
  `Reporter` prints it through a device.
- `Codex` / `CiCodex` (facade) and `CodexTools` (composition) tie everything together.

See `docs/ARCHITECTURE.md` for the full map.

### To add a new tool:

- Add a `Command` builder in `codex/infra/tools.py`.
- Compose it in `CodexTools`: `MultiProgram` for independent steps, `SequentialProgram` for dependent ones.
- Expose it through a `Codex` method and add a CLI command in `codex/infra/typer/`.
