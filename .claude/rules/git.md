---
description: Git workflow discipline — branch policy, worktrees, what the git-safety hook blocks
---

# Git workflow

## Branch policy

`main` is protected. Substantial development happens on a feature/fix branch
(e.g. `feat/research-agent-v0.1`). Ask before creating a new branch if it's
not obvious which one to use, and never merge/rebase/force-push without
being asked explicitly for that action.

For larger or parallel work, prefer the Superpowers `using-git-worktrees` and
`finishing-a-development-branch` skills over ad hoc branch juggling.

## Enforced by `.claude/hooks/git_guard.py` (PreToolUse, deterministic — not a suggestion)

This fires regardless of permission mode, before the action runs:

- `git push --force` / `-f` — blocked. `--force-with-lease` is allowed as the
  safe alternative (it fails instead of overwriting if the remote moved).
- `git reset --hard` — blocked (discards uncommitted work).
- `git clean -f` / any combined short flag containing `f` (`-fd`, `-fdx`, …) —
  blocked (deletes untracked files).
- `git branch -D` / `--delete --force` — blocked (force branch delete).
  Plain `git branch -d` (safe, merged-only delete) is allowed.
- `git checkout .` / `git restore .` — blocked (discards uncommitted changes
  across the tree).
- `rm -rf` / `Remove-Item -Recurse -Force` — blocked outright. Delete
  specific paths individually, or ask the user to run it manually in a real
  terminal.
- `git commit` while checked out on `main`/`master` — blocked.
- `git push` (bare, or explicitly naming `main`/`master`) while checked out
  on `main`/`master` — blocked.

If a hook denial fires and you believe the action is actually needed and
safe, don't work around it — tell the user what you were trying to do and
why, and let them run it or explicitly authorize it.

## Not enforced by the hook (use judgment)

Ordinary inspection (`status`, `diff`, `log`, `show`, `branch` with no
destructive flag) is never blocked and doesn't need pre-approval. Pushing a
feature branch, opening a PR, and non-destructive branch creation go through
normal permission prompting, not a hard block.
