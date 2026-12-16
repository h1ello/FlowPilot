# Working on FlowPilot

## Scope and security

- Inspect the working tree first. Preserve unrelated edits and limit work to the active issue.
- Treat roadmap entries as plans. Add dependencies only when the current issue needs them.
- Use the `flowpilot` Conda environment with Python 3.11. Do not create a separate virtual environment with venv, Poetry, or uv.
- Keep secrets out of code, logs, tests, and examples. Use placeholders in `.env.example`.
- Do not inspect personal files or credentials outside the repository.
- Leave licensing decisions to the project owner.

## Code and verification

- Keep package code under `src/flowpilot` and tests under `tests`.
- Prefer small typed functions and explicit error handling. Keep imports free of side effects.
- Add tests for behavior changes. Use deterministic fixtures and fake external services.
- Run `python -m pytest`, `python -m ruff check .`, and `python -m ruff format --check .` before handoff.
- Report actual results and any skipped checks. Update the README and Unreleased changelog when behavior changes.

## Git

- Review `git status --short` and the relevant diff before handoff.
- Commit or push only when explicitly requested. Keep each commit focused on one change.
- Use Conventional Commits, for example `chore: initialize Python package (#001)`.
