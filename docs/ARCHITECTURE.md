# Architecture

## Big picture

```
runner.cli()                      codex/runner.py
  └─ typer apps                   codex/infra/typer/root.py, testing.py   (CLI layer, thin)
       └─ Codex / CiCodex         codex/infra/service.py                   (facade: one method per command)
            └─ CodexTools         codex/infra/service.py                   (builds Executable trees)
                 ├─ tools.py      Command builders: Poetry, Uv, Ruff, MyPy, Deptry, Pytest, Pip, PyprojectFmt
                 ├─ program.py    Command, ExternalProgram, MultiProgram, BoundedProgram, LazyExecutable
                 ├─ pyproject.py  PyProjectToml (standards + non-destructive TOML merge)
                 └─ workflows/    YamlWorkflow subclasses -> .github/workflows/*.yml (via yamler.py)
            returns TaskResult -> .report(using=Reporter) -> .exit(using=typer.Exit)
```

Every CLI command has the same shape:

```python
Codex.target(Path(path)).ai(on=ai).ci(on=ci).<action>().report(using=reporter_for(ai=ai)).exit(using=typer.Exit)
```

## Core abstractions (`codex/infra/program.py`, `result.py`)

- **`Command`**: fluent argv builder. `append` splits plain strings on whitespace (strings starting with `'` are kept
  whole); `with_a`/`and_a(name=value)` add `--name=value`; `flag(name=True|False|None)` adds `--name`, `--no-name`
  or nothing. It is mutable internally even though the dataclass is frozen, and `flag`/`append` return `self`.
- **`Executable`** protocol: `execute() -> TaskResult` and `skip() -> TaskResult` (the same shape as `execute`, but
  nothing runs: every step is reported as skipped). Nothing runs until `execute()` is called.
  - `ExternalProgram(name, command)`: runs a subprocess, returns `ProgramResult` (stdout, stderr, exit code). A tool
    that cannot be started (not installed) is a normal failed step, not an exception.
  - `MultiProgram`: runs **every** sub-program in order and reports all of them, whatever happens to the others.
    `attach(program, when=...)` is the conditional hook.
  - `SequentialProgram`: runs sub-programs in order and **stops at the first failure**; the rest are reported as
    skipped (`skip()` also names the steps of nested groups).
  - `BoundedProgram`: setup (a `SequentialProgram`) / action / teardown. If setup fails the action is skipped; the
    teardown **always** runs, like `finally`, also when a step raises (used by `Poetry.export` and `Uv.export`: export
    requirements.txt, run, delete it; and by `SmokeTest`: check the container, remove it).
  - `LazyExecutable(inner, name=...)`: defers work until `execute()` (workflow sync, pyproject sync, docker build).
  - `ProjectRun`, in `tools.py`: wraps each attached `ExternalProgram` in `poetry run ...`, or in
    `uv run --no-sync --project <target> ...` when it is given `Uv`. When `codex` itself runs in the `.venv` of that
    project (Poetry: the one in the current directory; uv: the target), `ProjectProgram` starts the tool directly with
    the same variables (`VirtualEnv`), because every `poetry run` costs more than most tools. Any other setup (a global
    `codex` as in CI, another active environment, a subdirectory) still goes through the wrapper.
  - uv or Poetry is decided in one place, `CodexTools.uses_uv`: a `uv.lock` in the target folder (not in a parent)
    means uv. Every uv command names the target with `--project`; the working directory stays. With uv, `lint` and
    `test` also run `uv sync --check --frozen`, outside `uv run`; it never changes the environment.
- **`TaskResult`** protocol: `report(using: Reporter)` and `exit(using=None)`. `ComboResult.exit` returns the exit
  code of the **first failing** child (never a sum: sums wrap modulo 256 and could turn a failure into 0);
  `exit(using=typer.Exit)` raises with that code. `ProgramResult.skip()` makes a skipped, non-failing result.
- **`Reporter`** protocol (`result.py`: `success_of`, `failure_of`, `skipped_of`, `out`, `error`) is implemented by
  `DefaultReporter` / `SimpleReporter` / `AiReporter` in `reporters.py`; new methods must be added to all three.
  `TaskResult.report(using)` describes every step (via `describe`, which nested groups use) and then calls
  `Reporter.summary()` exactly once, so only the top level summarises. `reporter_for(ai=, silent=)` picks the reporter. They write through a
  `_Device` (`TyperDevice` in `typer/device.py`, or `SilentDevice` for `--silent`).

### `--ai` output mode

`--ai` / `CODEX_AI` is an output-only flag for AI agents (no side effects, independent of `--ci`, same exit codes).
`Codex.ai(on=)` sets `CodexTools.ai`, which makes the command builders add compact tool flags (`ruff check
--output-format=concise`, `mypy --no-pretty --no-error-summary`, `pytest -q --tb=short --no-header
--disable-warnings` without `--cov`/`--last-failed`, ...). The CLI layer uses `AiReporter`: one `PASS|FAIL|SKIP
<name>` line per step, tool output for failed steps only (paths relative to the cwd), one final
`RESULT: PASS|FAIL (<n> failed, <m> skipped)`. Wired into every command that runs tools (all but `version` and `amend`). Rule: every
command that runs tools should support `--ai` (typer option with `envvar="CODEX_AI"`, `.ai(on=ai)` before `.ci(on=ci)`
in the chain, `reporter_for(ai=ai)`), and any new tool flag must be verified against `<tool> --help`.

### Composing commands: the rules

1. **Independent checks -> `MultiProgram`.** The user wants every tool's output in one run (`lint`, `fix`, `sync`).
2. **Steps that depend on earlier ones -> `SequentialProgram`** (`install`, `push`: tag -> login -> push, and every
   CI "install, then tool" pair). Do not run a step whose prerequisite failed (e.g. never `docker push` after a
   failed login).
3. **Cleanup goes in `BoundedProgram.teardown`**, never at the end of a sequence, so it runs after failures too.
4. **Constructing a program tree must not run anything** (no file writes, no `git`, no subprocess). Anything with
   side effects or that reads state goes inside a `LazyExecutable` with a `name`, otherwise it cannot be skipped
   or ordered. `tests/unit/test_service.py::test_building_the_program_does_not_run_anything` guards this.
5. Every new `Executable` must implement `skip()`; every new reporter method goes into every reporter.
6. Tests: assert command lines as strings (see the `commands()` helper in `test_service.py`) and run/skip
   semantics with fake executables (`test_program.py`). Never call `.exit()`/`.execute()` inside an `assert`
   (the code-quality bot flags it on every PR): compute it into a variable first.

## Services (`codex/infra/service.py`)

- `Codex`: facade for the local mode. `.ci(on=True)` returns `CiCodex` instead.
- `CiCodex`: lint/unit/integration/behaviour, each prefixed with `tools.install()` (pip install pip+poetry, then
  `poetry install`; with uv only `uv sync --locked`). Unit/behaviour use `in_ci=True`.
- `CodexTools`: the one place that composes real command lines:
  - `sync`: first `PyProjectToml.sync` (standards merge, only if `pyproject.toml` exists; `--force` does not change
    it; a file it cannot merge fails this step and is left as it is). Then Dependabot + CheckCode workflows, plus the Build workflow only if `Dockerfile` exists, and the shared
    `CLAUDE.md` block (`claude_md.ClaudeMdBlock`: text between `apex-standards` markers is replaced, appended when the
    markers are missing, `CLAUDE.md` created when absent, malformed markers, or the block heading without markers, fail without writing; line endings kept).
    The block text is package data in `codex/infra/standards/claude_block.md`, equal to the fenced block in
    `docs/standards/CLAUDE-BLOCK.md` (a unit test enforces it). Markers quoted inside a fenced code example in a
    target `CLAUDE.md` count as markers. It also adds the line-ending rule `* text=auto eol=lf` to
    `.gitattributes` (`git_attributes.GitAttributesRule`, every project type): a missing file is created, otherwise the
    rule is inserted as the first line so that the project's own later rules still win; all other bytes are kept.
  - `lint`: `poetry check --strict`, `ruff format --check`, `deptry`, `ruff check`, `mypy`, all via `ProjectRun`.
    With uv: `uv sync --check --frozen` and `uv lock --check` instead of `poetry check`.
  - `fix`: `PyProjectToml.sync` (standards merge), then pyproject-fmt, `ruff format`, `ruff check --fix`.
  - `unit`/`integration`/`behaviour`: pytest (with `--cov`/`--last-failed` outside CI, hypothesis profile if
    installed), pytest on `tests/integration` after a requirements export, behave on `tests/features`.
  - `build`/`push`: docker build/tag/login/push (GHCR).
  - `smoke` (`codex smoke --tag <image>`, run after `build`; `smoke.SmokeTest`): starts the image detached with its own
    command on `127.0.0.1:8000`, with `--env-file` when the target has `.github/smoke.env`, and asks `/openapi.json`
    every second for up to 60 s. It passes on a 200 while the container is still running with no restart, and stops
    at once when the container does not. On failure it prints the last 50 log lines and the reason. The container is
    removed in the `BoundedProgram` teardown. Docker, the HTTP probe, the clock and sleep are injectable for tests.
- `Git`: `revision()` and `amend()`.

## pyproject standards (`codex/infra/pyproject.py`)

- `PyProjectToml.standards` is the gold-standard config (mypy, ruff select/ignore, coverage, deptry).
  **Edit here to change enforced rules.**
- `deep_merge(source=standards, destination=current)`: dicts merge recursively; a list that already holds every standard value
  is kept as it is (order and comments), otherwise the two are union-ed, sorted and written as a multiline array; `None`
  in standards deletes the key; any other value overwrites. It first edits a deep copy of
  the tomlkit document in place (keeps all comments), and only returns that if its data equals the plain merge
  (`_merge_plain`); otherwise it falls back to the plain merge (correct, but drops comments inside merged tables).
  Gotcha: tomlkit proxies for out-of-order tables go stale after a deletion, hence `_merge_into` re-resolves its
  target from the parent for every key. Dotted keys currently take the fallback path.
- `PyProjectFile.is_outdated()` compares current vs merged document; `sync()` writes only when different.

## Workflows (`codex/infra/workflows/`, `yamler.py`)

- `base.YamlWorkflow`: abstract `standards -> Yamler`; `sync()` writes only if content differs (or `force`), and
  prepends the "Auto Generated ... Do not edit manually" header when `disclaimer` is true. A `SettingError` from
  building the standards fails the step without writing.
- `build.py` puts "Check Docker image" (`codex smoke`) between build and push, on every push; a failure stops the push
  and the jobs that need `build`. A project switches it off with `smoke = false` under `[tool.codex]` in its
  `pyproject.toml` (`settings.ProjectSettings`, read from the target project; a value that is not a boolean, or
  unreadable TOML, fails `sync`).
- `ci.py` holds the `CiWorkflow` / `CiJob` builders; `validate.py` (check_code), `build.py`, `dependabot.py` and
  `package.py` (publish on a GitHub Release) define the concrete workflows. The generated CI uses the composite action in `setup/action.yml`
  (`ApexLTD/apexcodexpy/setup@main`). It installs the `apexcodexpy` version locked in the project's `uv.lock`, else
  `poetry.lock` (latest if the lock has none from an index; an explicit `codex:` input still wins), so generated
  workflows carry no codex version. With a `uv.lock` it also installs the pinned uv.
  The action is referenced at `@main` by every repo, so a change to `setup/action.yml` is live for all CI on merge.

## Where to change things

| Goal | Where |
|---|---|
| New CLI command | `typer/root.py` (or `testing.py` for `codex test ...`), plus a `Codex` method |
| New tool invocation | Builder class in `tools.py`, composed in `CodexTools` |
| New enforced rule | `PyProjectToml.standards` in `pyproject.py` |
| New/changed generated workflow | `workflows/*.py` (never the generated `.github/workflows/*.yml`) |
| How the image is checked | `smoke.py` |
| New per-project switch (`[tool.codex]`) | `settings.py` |
| Output formatting | `reporters.py`, `typer/device.py` |

## Gotchas

- `codex update` is `poetry update`, or `uv lock --upgrade` and `uv sync`. Both `codex sync` and `codex fix` write the `pyproject.toml` standards.
- `MultiProgram`/`SequentialProgram` hold a mutable list inside a frozen dataclass; programs are built then
  executed once.
- On Windows, set `PYTHONUTF8=1` when running linters directly; the CLI switches its own output to UTF-8
  (`codex/infra/console.py`, called from `runner.cli`).
- `codex test` with no subcommand runs `run_unit_tests(path="", ci=False)`.
- Generated workflows depend on the environment `codex sync` runs in: `check_code.yml` pins the Python version, and
  enables the integration/behaviour jobs only if `pytest-docker` / `behave` are installed (a missing job means a
  package was missing from that environment). It no longer pins the codex version: CI installs the locked one, so a
  codex release needs no workflow change in a project unless the generated output itself changed.
- `codex sync` decides what a project is from its files: `build_code.yml` only with a `Dockerfile` (a service),
  `package.yml` only with a `pyproject.toml` and no `Dockerfile` (a library). `CodexTools.is_library` holds the rule.
- The generated build job always builds the image, but pushes it only when the pushed commit changed something that
  ends up in the image: a step compares the commit with its parent (fail-safe: an unknown parent means deploy), and
  files under `tests/`, `docs/`, Markdown, the license, `.gitignore` and the non-deploy workflow files do not count.
  The step exposes `deploy` as a job output, and `sync` adds `if: needs.build.outputs.deploy == 'true'` to every
  other job that needs `build` (the project's own deploy job), so change-only-tests merges build but never deploy.
- `sync` compares content before writing and reports "Already up to date" without touching the file, so a
  hand-written file whose content already equals the generated one keeps no "Auto Generated" header (this is why
  this repo's own `package.yml` has none). `--force` rewrites it with the header.
- Unit tests live in `tests/unit` (merge, `Command`, workflows, tool command lines, run/skip semantics, console);
  integration and behaviour suites are still placeholders. Add a regression test with every fix, and check that it
  fails on the old code.
