"""End-to-end tests for the protected-write PreToolUse hook.

The hook only prints a permission decision; nothing here writes to any
protected file. Payloads are piped through the real hook process exactly as
Claude Code would deliver them.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parent.parent
HOOK_PATH = REPO_ROOT / ".claude" / "hooks" / "protected_write_guard.py"


def run_hook(
    file_path: str,
    tool_name: str = "Edit",
    project_dir: Path = REPO_ROOT,
) -> str | None:
    """Return the denial reason, or None if the hook allowed the write."""
    env = dict(os.environ, CLAUDE_PROJECT_DIR=str(project_dir))
    payload = {
        "tool_name": tool_name,
        "tool_input": {
            "notebook_path" if tool_name == "NotebookEdit" else "file_path": file_path
        },
        "cwd": str(project_dir),
    }
    result = subprocess.run(
        [sys.executable, str(HOOK_PATH)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env=env,
    )
    assert result.returncode == 0, result.stderr
    if not result.stdout.strip():
        return None
    decision = json.loads(result.stdout)["hookSpecificOutput"]
    assert decision["permissionDecision"] == "deny"
    return str(decision["permissionDecisionReason"])


@pytest.mark.parametrize(
    "relative",
    [
        ".claude/settings.json",
        ".claude/settings.local.json",
        ".claude/hooks/git_guard.py",
        ".claude/hooks/brand_new_hook.py",
        ".claude/rules/git.md",
        "CLAUDE.md",
        "src/research_agent/protected_paths.py",
    ],
)
def test_safety_configuration_writes_are_denied(relative: str) -> None:
    assert run_hook(str(REPO_ROOT / relative)) is not None, relative


@pytest.mark.parametrize(
    "relative",
    [
        "src/research_agent/controller.py",
        "tests/test_controller.py",
        "README.md",
        ".claude/skills/material-audit/SKILL.md",
        "docs/new-note.md",
    ],
)
def test_ordinary_project_writes_are_allowed(relative: str) -> None:
    assert run_hook(str(REPO_ROOT / relative)) is None, relative


def test_traversal_does_not_bypass_protection() -> None:
    tricky = str(REPO_ROOT / "src" / ".." / ".claude" / "settings.json")
    assert run_hook(tricky) is not None


def test_windows_separators_and_casing_do_not_bypass_protection() -> None:
    assert run_hook(f"{REPO_ROOT}\\.claude\\hooks\\git_guard.py") is not None
    assert run_hook(str(REPO_ROOT / ".CLAUDE" / "SETTINGS.JSON")) is not None
    assert run_hook(str(REPO_ROOT / "claude.md")) is not None
    assert run_hook(f"{REPO_ROOT}\\SRC\\research_agent\\PROTECTED_PATHS.PY") is not None


def test_relative_paths_are_resolved_against_the_project_root() -> None:
    assert run_hook(".claude/settings.json") is not None
    assert run_hook("src/research_agent/controller.py") is None


def test_notebook_edit_tool_is_covered() -> None:
    assert (
        run_hook(str(REPO_ROOT / ".claude" / "hooks" / "nb.ipynb"), "NotebookEdit")
        is not None
    )


def test_write_tool_is_covered() -> None:
    assert run_hook(str(REPO_ROOT / "CLAUDE.md"), "Write") is not None


def test_policy_source_is_denied_for_every_file_mutation_tool() -> None:
    target = str(REPO_ROOT / "src" / "research_agent" / "protected_paths.py")
    for tool_name in ("Edit", "Write", "NotebookEdit"):
        assert run_hook(target, tool_name) is not None


def test_unrelated_tools_are_ignored() -> None:
    assert run_hook(str(REPO_ROOT / "CLAUDE.md"), "Bash") is None


def test_paths_outside_the_project_are_left_to_normal_permissions(
    tmp_path: Path,
) -> None:
    assert run_hook(str(tmp_path / "settings.json")) is None


def test_fallback_list_still_denies_when_central_policy_is_missing(
    tmp_path: Path,
) -> None:
    """Would catch the hook failing open on core safety files if the policy
    module cannot be loaded (e.g. a broken or deleted src tree)."""
    assert run_hook(str(tmp_path / ".claude" / "settings.json"), "Edit", tmp_path)
    assert run_hook(str(tmp_path / "CLAUDE.md"), "Edit", tmp_path)
    assert (
        run_hook(
            str(tmp_path / "src" / "research_agent" / "protected_paths.py"),
            "Edit",
            tmp_path,
        )
        is not None
    )
    assert run_hook(str(tmp_path / "notes.md"), "Edit", tmp_path) is None
