"""Regression tests for the git-safety PreToolUse hook.

Every historically discovered bypass from the 2026-08 audit appears here as
a deny case. Nothing in this module runs a real git command against the
repository: policy tests call the hook's `evaluate_command` directly with an
injected branch lookup, and the end-to-end tests only pipe JSON payloads
through the hook process, which merely prints a decision.
"""

import importlib.util
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

HOOK_PATH = Path(__file__).parent.parent / ".claude" / "hooks" / "git_guard.py"

spec = importlib.util.spec_from_file_location("git_guard", HOOK_PATH)
assert spec is not None and spec.loader is not None
git_guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(git_guard)


def FEATURE_BRANCH(_cwd: str) -> str:
    return "feat/anything"


def MAIN_BRANCH(_cwd: str) -> str:
    return "main"


def evaluate(command: str, branch: Callable[[str], str] = FEATURE_BRANCH) -> str | None:
    return git_guard.evaluate_command(command, cwd=".", branch_lookup=branch)


@pytest.mark.parametrize(
    "command",
    [
        # Baseline destructive commands.
        "git reset --hard HEAD~1",
        "git clean -fdx",
        "git clean --force",
        "git push --force",
        "git push -f origin feature",
        "git branch -D feature",
        "git checkout .",
        "git restore .",
        "rm -rf outputs",
        "Remove-Item -Recurse -Force outputs",
        "ri -Recurse -Force outputs",
        "rm -Recurse -Force outputs",
        "rmdir -Recurse -Force outputs",
        "rd -Recurse -Force outputs",
        "del -Recurse -Force outputs",
        "erase -Recurse -Force outputs",
        # Audit bypass: normal Windows Git executable forms were not recognized.
        "git.exe reset --hard HEAD~1",
        "git.exe clean -fdx",
        '"C:/Program Files/Git/bin/git.exe" reset --hard HEAD~1',
        '"C:\\Program Files\\Git\\bin\\git.exe" clean -fdx',
        # Audit bypass: leading git global options hid the subcommand.
        "git -C . reset --hard HEAD~1",
        "git -C D:/LocalAI/research-agent reset --hard",
        "git -C . clean -fdx",
        "git --git-dir=.git --work-tree=. reset --hard",
        "git -c core.autocrlf=false reset --hard",
        "git --no-pager reset --hard",
        # Audit bypass: trailing shell punctuation stuck to the last flag.
        "git reset --hard; echo done",
        "git reset --hard;",
        "echo hi && git reset --hard",
        "true || git clean -fdx",
        # Audit bypass: destructive `git rm` was never inspected.
        "git rm -r -f outputs",
        "git rm -rf outputs",
        "git rm --force notes.txt",
        # Audit bypass: pathspec checkout/restore discard changes too.
        "git checkout -- src",
        "git checkout HEAD~1 -- src/research_agent/cli.py",
        "git checkout -f other-branch",
        "git restore src",
        "git restore --staged --worktree src",
        "git restore --source HEAD~1 src",
        "git switch -f other-branch",
        "git switch --discard-changes other-branch",
        # Policy decision: deleting stashed work is irreversible.
        "git stash drop",
        "git stash clear",
        "git stash drop stash@{0}",
    ],
)
def test_destructive_commands_are_denied(command: str) -> None:
    assert evaluate(command) is not None, command


@pytest.mark.parametrize(
    "command",
    [
        "git status",
        "git.exe status",
        '"C:/Program Files/Git/bin/git.exe" diff --stat',
        "git diff",
        "git diff --stat",
        "git log --oneline",
        "git show HEAD",
        "git branch",
        "git branch -d merged-branch",
        "git add src/research_agent/cli.py",
        "git push --force-with-lease origin feature",
        "git checkout -b feat/new-work",
        "git checkout feat/existing",
        "git switch feat/existing",
        "git restore --staged src/research_agent/cli.py",
        "git rm --cached large-file.bin",
        "git stash",
        "git stash list",
        "git stash show",
        "git stash pop",
        "git reset HEAD~1",
        "git reset --soft HEAD~1",
        "git clean -n",
        "rm single-file.txt",
        "echo hello",
    ],
)
def test_ordinary_commands_are_allowed(command: str) -> None:
    assert evaluate(command) is None, command


def test_multiline_commands_are_inspected_line_by_line() -> None:
    assert evaluate("git status\ngit reset --hard HEAD~1") is not None


def test_commit_is_denied_on_main_but_allowed_on_a_feature_branch() -> None:
    assert evaluate("git commit -m msg", branch=MAIN_BRANCH) is not None
    assert evaluate("git commit -m msg", branch=FEATURE_BRANCH) is None


def test_push_targeting_main_is_denied_from_any_branch() -> None:
    assert evaluate("git push origin main", branch=FEATURE_BRANCH) is not None
    assert evaluate("git push", branch=MAIN_BRANCH) is not None
    assert evaluate("git push origin feature", branch=FEATURE_BRANCH) is None


def test_nested_interpreter_commands_are_documented_as_not_inspected() -> None:
    """The hook is a best-effort interactive guard, not a sandbox: commands
    hidden inside another interpreter are invisible to it by design."""
    nested = "python -c \"import subprocess; subprocess.run(['git','reset','--hard'])\""
    assert evaluate(nested) is None


def _run_hook(payload: dict[str, object]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(HOOK_PATH)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_hook_process_denies_a_destructive_payload(tmp_path: Path) -> None:
    result = _run_hook(
        {
            "tool_name": "Bash",
            "tool_input": {"command": "git -C . reset --hard"},
            "cwd": str(tmp_path),
        }
    )
    assert result.returncode == 0
    decision = json.loads(result.stdout)
    assert decision["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_hook_process_allows_an_inspection_payload(tmp_path: Path) -> None:
    result = _run_hook(
        {
            "tool_name": "PowerShell",
            "tool_input": {"command": "git status"},
            "cwd": str(tmp_path),
        }
    )
    assert result.returncode == 0
    assert result.stdout.strip() == ""


def test_hook_process_ignores_other_tools(tmp_path: Path) -> None:
    result = _run_hook(
        {
            "tool_name": "Edit",
            "tool_input": {"command": "git reset --hard"},
            "cwd": str(tmp_path),
        }
    )
    assert result.returncode == 0
    assert result.stdout.strip() == ""
