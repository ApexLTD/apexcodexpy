# Architecture

## Big picture

```
runner.cli()                      codex/runner.py
  └─ typer apps                   codex/infra/typer/root.py, testing.py   (CLI layer, thin)
       └─ Codex / CiCodex         codex/infra/service.py                   (facade: one method per command)
            └─ CodexTools         codex/infra/service.py                   (builds Executable trees)
                 ├─ tools.py      Command builders: Poetry, Ruff, MyPy, Deptry, Pytest, Pip, PyprojectFmt
                 ├─ program.py    Command, ExternalProgram, MultiProgram, BoundedProgram, LazyExecutable
                 ├─ pyproject.py  PyProjectToml (standards + non-destructive TOML merge)
                 └─ workflows/    YamlWorkflow subclasses -> .github/workflows/*.yml (via yamler.py)
            returns TaskResult -> .report(using=Reporter) -> .exit(using=typer.Exit)
```

Every CLI command has the same shape:

```python
Codex.target(Path(path)).ci(on=ci).<action>().report(using=DefaultReporter()).exit(using=typer.Exit)
```

## Core abstractions (`codex/infra/program.py`, `result.py`)

- **`Command`**: fluent argv builder. `append` splits plain strings on whitespace (strings starting with `'` are kept
  whole); `with_a`/`and_a(name=value)` add `--name=value`; `flag(name=True|False|None)` adds `--name`, `--no-name`
  or nothing. It is mutable internally even though the dataclass is frozen, and `flag`/`append` return `self`.
- **`Executable`** protocol: `execute() -> TaskResult`. Nothing runs until `execute()` is called.
  - `ExternalProgram(name, command)`: runs a subprocess, returns `ProgramResult` (stdout, stderr, exit code).
  - `MultiProgram`: runs sub-programs in order, returns `ComboResult`. It does NOT stop on first failure.
    `attach(program, when=...)` is the conditional hook.
  - `BoundedProgram`: setup / action / teardown (used by `Poetry.export`: export requirements.txt, run, delete it).
  - `LazyExecutable`: defers work (used by workflow sync so file IO happens at execute time).
  - `PoetryRun`, in `tools.py`: wraps each attached `ExternalProgram` in `poetry run ...`.
- **`TaskResult`** protocol: `report(using: Reporter)` and `exit(using=None)`. `ComboResult.exit` sums the exit
  codes of its children; `exit(using=typer.Exit)` raises with that code.
- **`Reporter`** protocol (`result.py`) is implemented by `DefaultReporter` / `SimpleReporter` in `reporters.py`. They write
  through a `_Device` (`TyperDevice` in `typer/device.py`, or `SilentDevice` for `--silent`).

## Services (`codex/infra/service.py`)

- `Codex`: facade for the local mode. `.ci(on=True)` returns `CiCodex` instead.
- `CiCodex`: lint/unit/integration/behaviour, each prefixed with `tools.install()` (pip install pip+poetry, then
  `poetry install`). Unit/behaviour use `in_ci=True`.
- `CodexTools`: the one place that composes real command lines:
  - `sync`: Dependabot + CheckCode workflows, plus the Build workflow only if `Dockerfile` exists.
  - `lint`: `poetry check --strict`, `ruff format --check`, `deptry`, `ruff check`, `mypy`, all via `poetry run`.
  - `fix`: `PyProjectToml.sync` (standards merge), then pyproject-fmt, `ruff format`, `ruff check --fix`.
  - `unit`/`integration`/`behaviour`: pytest (with `--cov`/`--last-failed` outside CI, hypothesis profile if
    installed), pytest on `tests/integration` after a poetry export, behave on `tests/features`.
  - `build`/`push`: docker build/tag/login/push (GHCR).
- `Git`: `revision()` and `amend()`.

## pyproject standards (`codex/infra/pyproject.py`)

- `PyProjectToml.standards` is the gold-standard config (mypy, ruff select/ignore, coverage, deptry).
  **Edit here to change enforced rules.**
- `deep_merge(source=standards, destination=current)`: dicts merge recursively; lists are union-ed, sorted and written
  as multiline arrays; `None` in standards deletes the key; any other value overwrites. It first edits a deep copy of
  the tomlkit document in place (keeps all comments), and only returns that if its data equals the plain merge
  (`_merge_plain`); otherwise it falls back to the plain merge (correct, but drops comments inside merged tables).
  Gotcha: tomlkit proxies for out-of-order tables go stale after a deletion, hence `_merge_into` re-resolves its
  target from the parent for every key. Dotted keys currently take the fallback path.
- `PyProjectFile.is_outdated()` compares current vs merged document; `sync()` writes only when different.

## Workflows (`codex/infra/workflows/`, `yamler.py`)

- `base.YamlWorkflow`: abstract `standards -> Yamler`; `sync()` writes only if content differs (or `force`), and
  prepends the "Auto Generated ... Do not edit manually" header when `disclaimer` is true.
- `ci.py` holds the `CiWorkflow` / `CiJob` builders; `validate.py` (check_code), `build.py`, `dependabot.py` define
  the concrete workflows. The generated CI uses the composite action in `setup/action.yml`
  (`ApexLTD/apexcodexpy/setup@main`) to install a pinned `apexcodexpy` version.

## Where to change things

| Goal | Where |
|---|---|
| New CLI command | `typer/root.py` (or `testing.py` for `codex test ...`), plus a `Codex` method |
| New tool invocation | Builder class in `tools.py`, composed in `CodexTools` |
| New enforced rule | `PyProjectToml.standards` in `pyproject.py` |
| New/changed generated workflow | `workflows/*.py` (never the generated `.github/workflows/*.yml`) |
| Output formatting | `reporters.py`, `typer/device.py` |

## Gotchas

- The README is out of date: `codex update` is `poetry update`, and standards syncing is `codex sync [--force]`
  (also run as part of `codex fix`). `amend`, `install`, `lock`, `build`, `push`, `version` also exist.
- `MultiProgram` is a mutable list inside a frozen dataclass; programs are built then executed once.
- `Poetry.export().teardown` uses `rm`, which is not available on plain Windows shells.
- `codex test` with no subcommand runs `run_unit_tests(path="", ci=False)`.
- Generated workflows depend on the environment `codex sync` runs in: `check_code.yml` pins the *installed* codex
  version and Python version, and enables the integration/behaviour jobs only if `pytest-docker` / `behave` are
  installed. To refresh the CI pin after a release, run the released codex (e.g. in a throwaway venv with
  `apexcodexpy==X.Y.Z` and `behave` installed) as `codex sync --path .`, and check the diff only changes the
  version/date header and the `codex:` pin (a missing job means a package was missing from that environment).
- Tests are essentially empty (placeholder samples), so there is no safety net: add unit tests with changes.
