"""PreToolUse hook: block destructive git operations and direct main/master edits.

Reads the Claude Code PreToolUse JSON payload from stdin. Applies only to the
Bash and PowerShell tools. Fails open (exit 0, no decision) on any parsing
error or unexpected exception, so a bug here can never brick the session.

Scope and honesty: this is a BEST-EFFORT INTERACTIVE GUARD, not an OS-level
sandbox or a security boundary. It parses the literal command string, so it
cannot see commands hidden inside another interpreter (`python -c ...`,
scripts, aliases) or constructed dynamically. Real isolation for unattended
automation requires OS/container/filesystem-level confinement.

Blocked, regardless of permission mode or allow rules (hook decisions take
priority over permission rules):
  - `git push --force` / `-f` (but not `--force-with-lease`, the safe variant)
  - `git reset --hard`
  - `git clean -f` (and combined short flags like `-fd`, `-fdx`)
  - `git branch -D` / `--delete --force` (force branch delete)
  - `git rm` with a force flag (`-f`, `-rf`, `--force`) unless `--cached`
  - `git checkout` discarding changes (`.`, a `--` pathspec, or `-f`)
  - `git restore` touching the worktree (any pathspec that is not
    `--staged`-only)
  - `git switch -f` / `--discard-changes`
  - `git stash drop` / `git stash clear` (irreversibly delete stashed work)
  - `rm -rf` / `Remove-Item -Recurse -Force` style broad recursive deletes
  - `git commit` or a bare `git push` while checked out on main/master
  - `git push` explicitly naming main/master

Leading git global options (`-C <path>`, `--git-dir`, `--work-tree`,
`-c k=v`, `--no-pager`, ...) are skipped before the subcommand is
identified, and shell separators (`;`, `&&`, `||`, `|`) split the command
into independently inspected segments.
"""

import json
import os
import re
import shlex
import subprocess
import sys
from collections.abc import Callable

MAIN_BRANCHES = {"main", "master"}

# git global options that consume the following token as their argument.
GIT_GLOBAL_OPTIONS_WITH_VALUE = {
    "-C",
    "-c",
    "--git-dir",
    "--work-tree",
    "--namespace",
    "--exec-path",
    "--super-prefix",
    "--config-env",
}

POWERSHELL_REMOVE_ITEM_ALIASES = {
    "remove-item",
    "ri",
    "rm",
    "rmdir",
    "rd",
    "del",
    "erase",
}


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


def _tokenize(line: str) -> list[str]:
    # punctuation_chars makes `;`, `|`, `&` come out as standalone tokens
    # instead of sticking to the previous word (`--hard;`), which is exactly
    # the trailing-punctuation bypass the 2026-08 audit found.
    try:
        lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        return list(lexer)
    except ValueError:
        return re.split(r"[;&|()]+|\s+", line)


def split_segments(command: str) -> list[list[str]]:
    # Newlines are statement separators for the Bash/PowerShell tools, so
    # split per line first; shell operators then split each line further.
    segments: list[list[str]] = []
    for line in command.splitlines():
        line = line.strip()
        if not line:
            continue
        current: list[str] = []
        for token in _tokenize(line):
            if token and all(ch in ";&|()<>" for ch in token):
                if current:
                    segments.append(current)
                current = []
            elif token:
                current.append(token)
        if current:
            segments.append(current)
    return segments


def parse_git_invocation(rest: list[str]) -> tuple[str, list[str]] | None:
    """Return (subcommand, args) from the tokens after `git`, skipping any
    leading global options such as `-C <path>` or `--git-dir=<path>`."""
    index = 0
    while index < len(rest):
        token = rest[index]
        if not token.startswith("-"):
            return token.lower(), rest[index + 1 :]
        if token in GIT_GLOBAL_OPTIONS_WITH_VALUE:
            index += 2
        else:
            # Flags like --no-pager/-p, or --option=value forms.
            index += 1
    return None


def is_git_executable(head: str) -> bool:
    """Recognize `git` and ordinary Windows executable spellings only."""
    normalized = head.replace("\\", "/").rstrip("/").casefold()
    executable = normalized.rsplit("/", maxsplit=1)[-1]
    return executable in {"git", "git.exe"}


def _combined_short_flags(args: list[str]) -> str:
    return "".join(
        token[1:]
        for token in args
        if token.startswith("-") and not token.startswith("--")
    )


def check_git(subcmd: str, args: list[str]) -> str | None:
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
                "Use a plain `git reset`, or ask the user before discarding work."
            )
        return None

    if subcmd == "clean":
        if "--force" in args_lower or "f" in _combined_short_flags(args).lower():
            return "`git clean -f` deletes untracked files and is blocked."
        return None

    if subcmd == "branch":
        if "-D" in args or ("--delete" in args_lower and "--force" in args_lower):
            return "`git branch -D` (force branch delete) is blocked."
        for arg in args:
            if arg.startswith("-") and not arg.startswith("--") and "D" in arg:
                return "`git branch` with a force-delete flag is blocked."
        return None

    if subcmd == "rm":
        if "--cached" in args_lower:
            return None
        if "--force" in args_lower or "f" in _combined_short_flags(args).lower():
            return (
                "`git rm --force` deletes files from the working tree and is "
                "blocked. Use `git rm --cached` to unstage without deleting, "
                "or ask the user to delete files."
            )
        return None

    if subcmd == "checkout":
        if "." in args:
            return (
                "`git checkout .` discards uncommitted changes and is blocked. "
                "Commit first if you need to preserve them."
            )
        if "--" in args:
            return (
                "`git checkout -- <path>` discards uncommitted changes to that "
                "path and is blocked. Commit first if you need to preserve them."
            )
        if "-f" in args or "--force" in args_lower:
            return (
                "`git checkout --force` can discard uncommitted changes and is blocked."
            )
        return None

    if subcmd == "restore":
        staged_only = "--staged" in args_lower and not (
            "--worktree" in args_lower or "-W" in args
        )
        if staged_only:
            return None
        has_pathspec = any(not a.startswith("-") for a in args)
        if has_pathspec or "." in args:
            return (
                "`git restore` overwrites uncommitted working-tree changes and "
                "is blocked (only `git restore --staged <path>` is allowed). "
                "Commit first if you need to preserve them."
            )
        return None

    if subcmd == "switch":
        if "-f" in args or "--force" in args_lower or "--discard-changes" in args_lower:
            return (
                "`git switch --force/--discard-changes` throws away uncommitted "
                "changes and is blocked."
            )
        return None

    if subcmd == "stash":
        if args_lower[:1] in (["drop"], ["clear"]):
            return (
                f"`git stash {args_lower[0]}` permanently deletes stashed work "
                "and is blocked. Ask the user to run it manually."
            )
        return None

    return None


def check_broad_delete(head: str, rest: list[str]) -> str | None:
    lowered_head = head.lower()
    rest_lower = [r.lower() for r in rest]

    if lowered_head == "rm":
        combined_short = _combined_short_flags(rest).lower()
        has_recursive = "r" in combined_short or "--recursive" in rest_lower
        has_force = "f" in combined_short or "--force" in rest_lower
        if has_recursive and has_force:
            return (
                "`rm -rf`-style recursive force delete is blocked. Delete "
                "specific paths individually, or ask the user to run it manually."
            )
        return None

    if lowered_head in POWERSHELL_REMOVE_ITEM_ALIASES:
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
            check=False,
        )
        if result.returncode == 0:
            return result.stdout.strip().lower()
    except Exception:
        pass
    return ""


def check_main_branch(
    subcmd: str, args: list[str], cwd: str, branch_lookup: Callable[[str], str]
) -> str | None:
    args_lower = [a.lower() for a in args]

    if subcmd == "commit":
        branch = branch_lookup(cwd)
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
        branch = branch_lookup(cwd)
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


def evaluate_command(
    command: str,
    cwd: str,
    branch_lookup: Callable[[str], str] = current_branch,
) -> str | None:
    """Return a denial reason for the first blocked segment, or None."""
    for segment in split_segments(command):
        if not segment:
            continue
        head, rest = segment[0], segment[1:]
        if is_git_executable(head):
            invocation = parse_git_invocation(rest)
            if invocation is None:
                continue
            subcmd, args = invocation
            reason = check_git(subcmd, args) or check_main_branch(
                subcmd, args, cwd, branch_lookup
            )
        else:
            reason = check_broad_delete(head, rest)
        if reason:
            return reason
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

    reason = evaluate_command(command, cwd)
    if reason:
        deny(reason)

    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(0)
