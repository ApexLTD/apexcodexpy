<!-- apex-standards:start (managed by codex sync, do not edit) -->
## Shared rules
- Use codex for checks, not raw tools: `uv run codex lint --ai`, `uv run codex test unit --ai`, `uv run codex fix` (plain `codex` can be another, global version). Set `PYTHONUTF8=1` on Windows. Lint and tests must pass before you finish; report the real output.
- `.github/workflows/*` are generated ("Do not edit manually"). Change the generator in apexcodexpy, then run `uv run codex sync`. Try `[tool.ruff]`/`[tool.mypy]` changes with `uv run codex fix` on a copy of `pyproject.toml` first.
- Work on a branch, open a PR, squash-merge with the PR number in the subject. Push, open PRs or merge only when the user asks, in the message or as a standing instruction for the session (such as an orchestrated run). Update `main` with `git pull --ff-only`.
- Never print or commit `.env` files, tokens, local databases or logs. No machine-specific paths in committed files.
- Add a test with every fix and make sure it can fail. Approval tests end in `.verify()`; approve once, never loop.
- `core` must not import `infra`. Prefer fakes (`tests/doubles.py`, `tests/fake.py`) over mocks. SQL uses parameters, never string-built queries.
- A library is released only by publishing a GitHub Release `vX.Y.Z` (`package.yml`); merging to `main` does not release, and the placeholder version in `pyproject.toml` is never bumped. Publishing to a package index is permanent: ask first.
- Details: apexcodexpy `docs/standards/` (`STANDARDS.md`, `AGENT-GUIDE.md`).
<!-- apex-standards:end -->
