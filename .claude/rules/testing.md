---
description: Exact validation commands and order for Python changes in this repo
paths:
  - "src/**"
  - "tests/**"
  - "pyproject.toml"
---

# Testing and validation

Exact commands, in order, for a change under `src/` or `tests/`:

```powershell
uv run pytest tests/test_<touched_module>.py -q   # targeted first
uv run ruff check .
uv run ruff format --check .
uv run basedpyright
uv run pytest -q                                   # full suite before calling it done
```

This matches `docs/superpowers/plans/2026-08-21-research-agent-v0.1.md` Task 5's
validation step — reuse that exact command line for the full-repo pass:

```powershell
uv run pytest -q; uv run ruff check .; uv run ruff format --check .; uv run basedpyright
```

The optional live/integration check for changes that touch runtime behavior:

```powershell
uv run research-agent "a real research question"
Get-ChildItem outputs -Recurse
```

Inspect the generated `outputs/<run-id>/report.md` and `events.jsonl` before
reporting the change as validated — a clean exit code from the CLI is not
sufficient on its own; Ollama or a provider can fail mid-run and still
produce a fallback report.

## Fast per-edit feedback vs. full validation

`.claude/hooks/post_edit_python_check.py` runs `ruff check` on just the file
you edited, immediately, as a nudge — it is not a substitute for the full
sequence above before you call a change done. `.claude/hooks/
stop_completion_reminder.py` checks whether *some* validation command ran
after your last Python edit this turn; it does not check that it passed, and
it cannot verify you ran the *right* one. Passing the reminder is not the
same as being validated.

Don't run the full suite as ceremony for ordinary docs, `.claude/` config,
or `CLAUDE.md` changes that don't touch Python. Changes to
`.claude/hooks/*.py` are Python changes: run the relevant hook regression
tests plus `uv run ruff check .`, `uv run ruff format --check .`, and
`uv run basedpyright`; run the full suite before calling a hook change done.
