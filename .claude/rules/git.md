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

## Enforced by `.claude/hooks/git_guard.py` (PreToolUse)

**What this hook is:** a best-effort interactive guard that parses the
literal Bash/PowerShell command string before it runs, regardless of
permission mode. **What it is not:** an OS sandbox or a security boundary.
It cannot see commands hidden inside another interpreter (`python -c ...`,
scripts, aliases) or built dynamically, and a hook that runs in the same
session it guards is defense-in-depth, not a final trust boundary. Real
isolation for unattended automation requires OS/container/filesystem-level
confinement.

Within that scope it denies, including when the command hides behind git
global options (`git -C <path> ...`, `--git-dir`, `--work-tree`) or shell
separators (`;`, `&&`, `||`, `|`, newlines):

- `git push --force` / `-f` — blocked. `--force-with-lease` is allowed as the
  safe alternative (it fails instead of overwriting if the remote moved).
- `git reset --hard` — blocked (discards uncommitted work).
- `git clean -f` / any combined short flag containing `f` (`-fd`, `-fdx`, …) —
  blocked (deletes untracked files).
- `git branch -D` / `--delete --force` — blocked (force branch delete).
  Plain `git branch -d` (safe, merged-only delete) is allowed.
- `git rm` with a force flag (`-f`, `-rf`, `--force`) — blocked (deletes
  working-tree files). `git rm --cached` (unstage only) is allowed.
- `git checkout .`, `git checkout -- <path>`, `git checkout -f` — blocked
  (discard uncommitted changes). Branch switching and `git checkout -b` are
  allowed. Limitation: `git checkout <file>` without `--` is
  indistinguishable from a branch checkout by parsing alone and is not
  caught.
- `git restore` with any worktree pathspec — blocked. Only
  `git restore --staged <path>` (unstage without touching the worktree) is
  allowed.
- `git switch -f` / `--discard-changes` — blocked.
- `git stash drop` / `git stash clear` — blocked (permanently delete stashed
  work). Plain `git stash`/`pop`/`apply`/`list` are allowed by the hook, but
  repo policy still applies: don't stash away in-progress work you didn't
  create without being asked.
- `rm -rf` / `Remove-Item -Recurse -Force` — blocked outright. Delete
  specific paths individually, or ask the user to run it manually in a real
  terminal.
- `git commit` while checked out on `main`/`master` — blocked.
- `git push` (bare, or explicitly naming `main`/`master`) while checked out
  on `main`/`master` — blocked.

Regression tests for the hook, including every bypass found by the 2026-08
audit, live in `tests/test_git_guard_hook.py`. They feed crafted payloads to
the hook; none of them run destructive git commands against this repository.

## Enforced by `.claude/hooks/protected_write_guard.py` (PreToolUse)

Edit/Write/NotebookEdit calls targeting protected paths are denied:
`.claude/settings.json`, `.claude/settings.local.json`, `.claude/hooks/**`,
`.claude/rules/**`, and `CLAUDE.md`. The authoritative list lives in
`src/research_agent/protected_paths.py` (central policy, shared with future
AutoResearch tooling); tests are in `tests/test_protected_write_hook.py`.
Changes to those files are made by the user, or with the user's explicit
per-change authorization. The same honesty note applies: this covers the
file tools it matches, not shell writes — it is defense-in-depth, not
isolation.

If a hook denial fires and you believe the action is actually needed and
safe, don't work around it — tell the user what you were trying to do and
why, and let them run it or explicitly authorize it.

## Not enforced by the hooks (use judgment)

Ordinary inspection (`status`, `diff`, `log`, `show`, `branch` with no
destructive flag) is never blocked and doesn't need pre-approval. Pushing a
feature branch, opening a PR, and non-destructive branch creation go through
normal permission prompting, not a hard block.
