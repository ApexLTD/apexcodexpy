# Engineering standards

The practices that `apexcodexpy` (`codex`) enforces and that projects using it follow. This document is general:
it names no products, clients, hosts or internal systems. Project-specific facts belong in the project's own
`CLAUDE.md` or in a private handbook, never here.

## 1. Stack

- Python, **uv** (`pyproject.toml` + `uv.lock`) or **Poetry** (`pyproject.toml` + `poetry.lock`), virtualenv in the
  repo root (`.venv`). A project with a `uv.lock` uses uv, also when it has a `poetry.lock`; any other uses Poetry.
- Services: FastAPI (REST builders from `apexdevkit`), Typer CLI, Alembic migrations, configuration from environment variables.
- Storage behind interfaces, so SQLite, in-memory and server databases are swappable by composition.
- Target Python: the latest stable the dependencies support (currently 3.13). Declare it once, in `pyproject.toml`.

## 2. Toolchain: `codex` is the source of truth

Local runs and CI run the same commands.

| Command | Does |
|---|---|
| `codex sync [--force]` | Regenerate the generated CI files in `.github/` (Dependabot, check, and build workflows) and the shared block in `CLAUDE.md`, add the LF rule to `.gitattributes`, and merge the shared ruff/mypy standards into `pyproject.toml` when there is one |
| `codex lint [--ci] [--ai]` | ruff + mypy + deptry |
| `codex fix [--unsafe]` | Merge the shared ruff/mypy standards into `pyproject.toml` (non-destructive: project additions survive), then `pyproject-fmt`, `ruff format` and `ruff check --fix` (edits files) |
| `codex test unit\|integration\|behaviour [--ci] [--ai]` | pytest with coverage |
| `codex build` / `push` / `install` / `lock` / `update` | Docker build, image push, uv or Poetry wrappers |
| `codex smoke --tag <image>` | Start the built image and check that it serves `/openapi.json` |

- Agents: pass **`--ai`** (or set `CODEX_AI=1`) for compact output. On Windows set `PYTHONUTF8=1`.
- `codex test unit` reruns with `--lf`: after a failure it reruns only the failures; run it again once green for the real total.
- Do not add parallel check scripts or Makefile targets that duplicate codex.
- A missing module is a lint error (`import-not-found`): install and declare the dependency, or fix the import. An installed package without type information stays silent. `mypy` also stays silent about some uninstalled packages that have separate stub packages (such as `requests`); `deptry` still reports one that is not declared.
- Generated workflow files say "Do not edit manually". Change the generator in `codex/infra/workflows/` and regenerate.

## 3. Code layout

```
<pkg>/core/      pure domain: entities, services, use cases, observers   (no I/O)
<pkg>/infra/     adapters: storage, REST, external clients, migrations
<pkg>/plugins/   optional integrations
<pkg>/runner/    composition root: CLI (Typer) and app wiring
migrations/      Alembic (excluded from ruff)
config/          per-environment defaults, never secrets
tests/unit  tests/approvals  tests/e2e|integration  tests/features
CLAUDE.md  docs/ARCHITECTURE.md  TODO.md  README.md
```
Libraries use a flat package. `core` never imports `infra`.

## 4. Code conventions

- `from __future__ import annotations` in every module; type-only imports under `if TYPE_CHECKING:`.
- Dataclasses everywhere, often `frozen=True, kw_only=True`; fluent builders (`with_*` returns `Self`).
- Public API re-exported in `__init__.py` with an explicit `__all__`.
- Deprecate rather than delete public API.
- Never `exec`/`eval` text from docs or data (ruff `S102`, `S307`).
- Build SQL with parameters; never format values into query strings (bandit B608).
- ruff with the full codex rule set; `PLR2004` and `TRY003` are ignored. mypy `strict = true`.
- Files are LF and UTF-8 (`.editorconfig`: 4 spaces for Python, 2 for YAML/JSON/Markdown). `codex sync` adds
  `* text=auto eol=lf` as the first line of `.gitattributes`; put exceptions (`*.bat text eol=crlf`) below it.

## 5. Testing

- pytest; tests mirror the package; names `test_should_<behavior>`.
- Fakes in `tests/doubles.py` or `tests/fake.py`; fake-data builders (`forge`); prefer in-memory fakes over mocks.
- Approval tests: every `approve...` chain must end in `.verify()` or it asserts nothing. Approve once; never loop an unsafe approve.
- Test environment through `pytest-env`; local test databases are gitignored.
- A new test must be able to fail: break the covered line, see red, restore.
- Never call `.execute()` or `.exit()` inside an `assert` expression.
- Every fix gets a regression test.

## 6. Git and review

- Keep `main` releasable. Work on a branch, open a PR, squash-merge with the PR number in the subject (`Add X (#123)`).
- Update with `git pull --ff-only`. Ask before destructive git actions (`reset --hard`, `checkout -f`, `branch -D`).
- Never commit `.env` files, tokens, local databases or logs. Never commit machine-specific paths.

## 7. CI and release

- CI on pull requests: `codex lint --ci`, then `codex test unit --ci`.
- Workflows request the minimum token permissions (`contents: read` unless a job must write).
- Libraries release through **GitHub Releases**: publishing a release tagged `vX.Y.Z` builds and publishes to the package index, so merging to `main` never releases. The tag is the only version source; `pyproject.toml` keeps the placeholder `0.0.0`. `codex sync` generates `.github/workflows/package.yml` for a project with a `pyproject.toml` and no `Dockerfile`; it and the Dependabot config use uv where there is a `uv.lock`, Poetry (`pip`) elsewhere. The release runbook is `RELEASING.md` in apexcodexpy.
- Do not publish on every push to `main` (CI patch bumps): it forces `[skip ci]` on every non-releasing PR and ties releases to merges.
- Publishing to a public index is permanent: get explicit approval first.
- Container images: pinned base image, a non-root `USER`, a `HEALTHCHECK`, requirements exported by `codex build`.
- A service image must start with its own command and answer `/openapi.json` with 200 on port 8000 without external systems. The build workflow checks this (`codex smoke`) before it pushes the image. Settings the start needs go into `.github/smoke.env` as fake values only, never real ones; keep that file tracked. `smoke = false` under `[tool.codex]` in `pyproject.toml` leaves the check out, for an image that cannot meet this.

## 8. Documentation per repository

`CLAUDE.md` (commands, layout, gotchas, rules; keep it short), `docs/ARCHITECTURE.md` (module map), `TODO.md` (open items), `README.md` (check it is not stale). Stale notes cost more than none.

## 9. Dependencies

Declare what the project needs and nothing the toolchain already brings. `codex lint` (deptry) is the judge.

- **Do not declare `ruff` or `mypy`** in a project that uses `apexcodexpy`: codex depends on them and runs them. No separate `lint` group, and no Makefile targets that call `ruff` or `mypy` directly; use `codex lint` and `codex fix`.
- **Do not declare `coverage` next to `pytest-cov`**: `pytest-cov` installs it. Declare `coverage` only if the code imports it.
- **Do not declare `approvaltests` next to `pytest-approvaltests`** unless the code imports `approvaltests` directly.
- **With `pytest-apex` 0.4 or newer**, do not re-declare what it installs (`faker`, `pytest-env`, `pytest-cov`, `coverage`, `approvaltests`, `pytest-approvaltests`, `pytest-sugar`), except where deptry reports the import as transitive (DEP003). Older releases install less (0.2 has no `faker` or `pytest-env`; 0.3 has no `faker`): check the locked version first. **`pytest` stays declared** in every project.
- Declare a package that the code imports directly, even when another dependency installs it (`fastapi`, `pydantic`): deptry requires it.
- Before removing a dependency, run `uv lock` (with a `uv.lock`) or `poetry lock`, then `codex lint` and `codex test unit`; restore it if any fails.
