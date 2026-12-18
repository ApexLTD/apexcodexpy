# Shared block for every project's CLAUDE.md

Planned: `codex sync` maintains this block between the markers, so edit the text here, never per project. It is
general on purpose: it is public and must not name internal systems. Keep it under about 15 lines.

```markdown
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
```

Open questions before building it into `codex sync`:
1. How `codex sync` finds the markers and what it does when a project has none (append at the end, or skip with a hint).
2. Overlap: some repos already state these rules; remove duplicates when applying so there is one source.
3. Length: the block adds about 10 lines to files that are 36 to 144 lines.
