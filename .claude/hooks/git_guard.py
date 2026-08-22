"""PreToolUse hook: block destructive git operations and direct main/master edits.

Reads the Claude Code PreToolUse JSON payload from stdin. Applies only to the
Bash and PowerShell tools. Fails open (exit 0, no decision) on any parsing
error or unexpected exception, so a bug here can never brick the session.

Blocked, regardless of permission mode or allow rules (hook decisions take
priority over permission rules):
  - `git push --force` / `-f` (but not `--force-with-lease`, the safe variant)
  - `git reset --hard`
  - `git clean -f` (and combined short flags like `-fd`, `-fdx`)
  - `git branch -D` / `--delete --force` (force branch delete)
  - `git checkout .` / `git restore .` (discard all uncommitted changes)
  - `rm -rf` / `Remove-Item -Recurse -Force` style broad recursive deletes
  - `git commit` or a bare `git push` while checked out on main/master
  - `git push` (or `push origin main`) explicitly targeting main/master
"""

import json
import os
import shlex
import subprocess
import sys

SHELL_OPERATORS = {"&&", "||", ";", "|"}
MAIN_BRANCHES = {"main", "master"}


def read_input() -> dict:
    try:
        return json.load(sys.stdin)
    except Exception:
        return {}


def deny(reason: str) -> None:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": reason,
                }
            }
        )
    )
    sys.exit(0)


def split_segments(command: str) -> list[list[str]]:
    # shlex.split() absorbs newlines as plain whitespace, so a multi-line
    # command (the common case for Bash/PowerShell tool calls) must be split
    # into per-line statements *before* shlex, or an embedded destructive
    # command that isn't the first line's first token is silently merged
    # into one segment headed by an unrelated token and never inspected.
    segments: list[list[str]] = []
    for line in command.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            line_tokens = shlex.split(line, posix=True)
        except ValueError:
            line_tokens = line.split()
        current: list[str] = []
        for token in line_tokens:
            if token in SHELL_OPERATORS:
                if current:
                    segments.append(current)
                current = []
            else:
                current.append(token)
        if current:
            segments.append(current)
    return segments


def check_git(rest: list[str]) -> str | None:
    if not rest:
        return None
    subcmd = rest[0].lower()
    args = rest[1:]
    args_lower = [a.lower() for a in args]

    if subcmd == "push":
        if "--force-with-lease" in args_lower:
            return None
        if "--force" in args_lower or "-f" in args:
            return (
                "`git push --force` is blocked by the git-safety hook. "
                "Use `git push --force-with-lease` if you must overwrite a "
                "remote branch, or ask the user to run a bare force push manually."
            )
        return None

    if subcmd == "reset":
        if "--hard" in args_lower:
            return (
                "`git reset --hard` discards uncommitted work and is blocked. "
                "Use `git stash` or a plain `git reset` instead."
            )
        return None

    if subcmd == "clean":
        if "--force" in args_lower:
            return "`git clean --force` deletes untracked files and is blocked."
        for arg in args:
            if arg.startswith("-") and not arg.startswith("--") and "f" in arg.lower():
                return "`git clean -f` deletes untracked files and is blocked."
        return None

    if subcmd == "branch":
        if "-D" in args or ("--delete" in args_lower and "--force" in args_lower):
            return "`git branch -D` (force branch delete) is blocked."
        for arg in args:
            if arg.startswith("-") and not arg.startswith("--") and "D" in arg:
                return "`git branch` with a force-delete flag is blocked."
        return None

    if subcmd in ("checkout", "restore"):
        if "." in args or ("--staged" in args_lower and "." in args):
            return (
                f"`git {subcmd} .` discards uncommitted changes and is blocked. "
                "Stash or commit first if you need to preserve them."
            )
        return None

    return None


def check_broad_delete(head: str, rest: list[str]) -> str | None:
    lowered_head = head.lower()
    rest_lower = [r.lower() for r in rest]

    if lowered_head == "rm":
        combined_short = "".join(
            t[1:] for t in rest if t.startswith("-") and not t.startswith("--")
        ).lower()
        has_recursive = "r" in combined_short or "--recursive" in rest_lower
        has_force = "f" in combined_short or "--force" in rest_lower
        if has_recursive and has_force:
            return (
                "`rm -rf`-style recursive force delete is blocked. Delete "
                "specific paths individually, or ask the user to run it manually."
            )
        return None

    if lowered_head in ("remove-item", "ri"):
        has_recurse = any(a.lower().startswith("-recurse") for a in rest)
        has_force = any(a.lower().startswith("-force") for a in rest)
        if has_recurse and has_force:
            return (
                "`Remove-Item -Recurse -Force` is a broad recursive delete and "
                "is blocked. Remove specific paths individually, or ask the "
                "user to run it manually."
            )
        return None

    return None


def current_branch(cwd: str) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", cwd, "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            return result.stdout.strip().lower()
    except Exception:
        pass
    return ""


def check_main_branch(rest: list[str], cwd: str) -> str | None:
    if not rest:
        return None
    subcmd = rest[0].lower()
    args = rest[1:]
    args_lower = [a.lower() for a in args]

    if subcmd == "commit":
        branch = current_branch(cwd)
        if branch in MAIN_BRANCHES:
            return (
                f"Direct commit on `{branch}` is blocked. Create or switch to "
                "a feature/fix branch first (see .claude/rules/git.md)."
            )
        return None

    if subcmd == "push":
        explicit_targets = {a for a in args_lower if a in MAIN_BRANCHES}
        if explicit_targets:
            return (
                f"Direct push to `{'/'.join(explicit_targets)}` is blocked. "
                "Push a feature branch instead."
            )
        branch = current_branch(cwd)
        if branch in MAIN_BRANCHES:
            non_flag_non_origin = [
                a for a in args if not a.startswith("-") and a.lower() != "origin"
            ]
            if not non_flag_non_origin:
                return (
                    f"`git push` while checked out on `{branch}` would push "
                    "directly to it. Switch to a feature branch first."
                )
        return None

    return None


def main() -> None:
    data = read_input()
    tool_name = data.get("tool_name", "")
    if tool_name not in ("Bash", "PowerShell"):
        sys.exit(0)

    tool_input = data.get("tool_input") or {}
    command = tool_input.get("command", "")
    if not command or not isinstance(command, str):
        sys.exit(0)

    cwd = data.get("cwd") or os.getcwd()

    for segment in split_segments(command):
        if not segment:
            continue
        head, rest = segment[0], segment[1:]
        if head.lower() == "git":
            reason = check_git(rest) or check_main_branch(rest, cwd)
        else:
            reason = check_broad_delete(head, rest)
        if reason:
            deny(reason)

    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(0)
