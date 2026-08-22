# Research Agent — Agent Instructions

Local, bounded technical-research CLI (Python + Ollama). See `README.md` for
setup/run instructions and the full safety-boundary description — don't
duplicate that here.

## Repository discipline

- Establish current branch and `git status` before substantial work.
- This repo already has real uncommitted work in progress — never reset,
  restore, stash, or clean it away without being asked.
- Check whether the thing you're about to build already exists before writing it.
- Substantial development happens on a feature/fix branch, not `main`.
  A hook enforces this for commits and pushes; see `.claude/rules/git.md`.
- Never commit, push, merge, rebase, or force an operation without explicit
  authorization for that specific action.

## Scope discipline

- Smallest coherent change for the task at hand; no unrelated refactoring.
- Investigation and planning do not by themselves authorize implementation —
  confirm before writing code from a plan.
- Distinguish measured evidence from inference/assumption in anything you report.
- Never fabricate benchmark results, citations, retrieved sources, or
  validation outcomes. If something wasn't run, say so.

## Validation order

For a Python change, prefer, in order: (1) the targeted test file(s) for what
changed, (2) `uv run ruff check .`, (3) `uv run ruff format --check .`,
(4) `uv run basedpyright`, (5) the broader `uv run pytest -q` suite,
(6) the live CLI run / integration check when the change touches runtime
behavior, (7) an AI code review for changes where the consequence of a miss
is high. Full detail and exact commands: `.claude/rules/testing.md`. Never
report a check as passing unless it actually ran and you saw the result.

## Research-agent-specific discipline

This agent's own safety model is the product, not an implementation detail —
see `.claude/rules/research-integrity.md` before touching `controller.py`,
`search.py`, `retrieval.py`, or `query_planner.py`. In short: never widen the
allowlisted tools/providers, never let retrieved content act as anything but
labeled untrusted evidence, preserve source provenance end to end, and don't
change production `research_agent` behavior during evaluation-only or
setup/tooling work.

## Multi-LLM workflow

This project is worked on across multiple tools: Claude Code for planning,
investigation, architecture, and review; Codex for substantial
implementation/debugging; Cursor for interactive navigation; local models for
cheap repeated eval loops; ChatGPT for architecture/orchestration discussion.
Default to planning and review here rather than large independent
implementation passes — don't duplicate expensive frontier-model work another
tool already did without a reason to re-derive it.

## Superpowers

The `superpowers` plugin is installed (user scope) and this repo already
follows its plan/spec conventions (`docs/superpowers/plans/`,
`docs/superpowers/specs/`). Use its skills for their intended workflows
(`writing-plans`, `executing-plans`, `test-driven-development`,
`systematic-debugging`, `requesting-code-review`, `using-git-worktrees`,
`finishing-a-development-branch`) rather than improvising an equivalent.
