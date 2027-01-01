# Guide for an agent working in one repository

General working agreement. A repo's own `CLAUDE.md` overrides it where more specific. This file names no
internal systems; organization-specific rules belong in a private handbook.

## Start

1. Confirm the branch and that the working tree is clean; if not, report it, do not discard anything. Then `git pull --ff-only`.
2. Read `CLAUDE.md`, `docs/ARCHITECTURE.md`, `TODO.md`. Do not re-explore the tree; the architecture doc is cheaper than grepping.
3. Take a baseline before changing anything:

```bash
export PYTHONUTF8=1
uv run codex lint --ai      # plain `codex` can be another, global version
uv run codex test unit --ai
```
Fallback when codex is not installed in the project: `uv run pytest`, `uv run mypy .` and `uv run ruff check .`.

## Do

- Branch from fresh `main`, make one focused change per PR.
- Add a test with every fix and watch it fail first. Follow the repo's test style (see [STANDARDS.md](STANDARDS.md) section 5).
- Respect the layering: `core` does not import `infra`.
- Run lint and unit tests before declaring done and report the real output tail, not "should pass".
- Update `CLAUDE.md`, `docs/ARCHITECTURE.md`, `README.md` and `TODO.md` in the same PR when behavior, commands, config keys or pins change.

## Do not

- Hand-edit generated workflows, or the `[tool.ruff]`/`[tool.mypy]` sections that `codex sync` and `codex fix` write, without trying `uv run codex fix` on a copy of `pyproject.toml` first.
- Bump a version the CI bumps itself.
- Print, commit or paste secrets: `.env` files, tokens, credentials, local databases, logs.
- Push, open PRs or merge unless the user asked in that message. Do not trigger deployments.
- Publish a package or create a release without explicit approval.
- Run destructive git commands or delete repositories without asking.
- Reach into other repositories from a single-repo session; write a note for the owner instead.

## Shipping

```bash
git push -u origin <branch>
gh pr create --fill
gh pr checks <n> --watch
gh pr merge <n> --squash      # only when the user says so
git switch main && git pull --ff-only
```

- Bump the locked codex (after changing the pin in `pyproject.toml`) with `uv lock --upgrade-package apexcodexpy`
  where there is a `uv.lock`, else `poetry update apexcodexpy`. A plain `lock` keeps the already locked version.
  Check with `uv run codex version` or `poetry run codex version`.
- Right after a release, PyPI's index can lag a few minutes: a CI job that fails with "Could not find a version that
  satisfies the requirement" is rerun (`gh run rerun <id> --failed`). Merge only after the rerun passes.
- Check what exists on the remote with `git ls-remote --heads origin`: `git branch -r` can show stale
  remote-tracking refs for branches that are already deleted.

## Finish: handoff note

What changed (files), commands run with their result tails, what you could not verify, new risks, follow-ups.

## Efficiency

- Skip `.venv`, caches, `.idea`, `.approval_tests_temp` and generated approval snapshots when searching.
- `uv run codex test unit` prints a long coverage table: use `--ai` or read only the tail.
- Mechanical work (renames, README fixes) does not need a large model or high effort.
