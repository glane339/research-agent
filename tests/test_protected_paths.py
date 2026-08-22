"""Central protected-path policy: the write boundary future AutoResearch obeys."""

from pathlib import Path

import pytest

from research_agent.protected_paths import (
    DEFAULT_SAFETY_CONFIG_PATHS,
    ProtectedPathPolicy,
    default_policy,
)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return tmp_path


@pytest.fixture
def policy(root: Path) -> ProtectedPathPolicy:
    return default_policy(root)


def test_default_policy_protects_claude_safety_configuration(
    policy: ProtectedPathPolicy, root: Path
) -> None:
    """Would catch the self-modifying-safety-config gap the audit identified."""
    for relative in (
        ".claude/settings.json",
        ".claude/settings.local.json",
        ".claude/hooks/git_guard.py",
        ".claude/hooks/new_hook.py",
        ".claude/rules/git.md",
        "CLAUDE.md",
        "src/research_agent/protected_paths.py",
    ):
        assert policy.is_protected(root / relative), relative
        assert policy.is_protected(relative), relative


def test_default_policy_allows_ordinary_project_files(
    policy: ProtectedPathPolicy, root: Path
) -> None:
    """Would catch the policy over-blocking normal development work."""
    for relative in (
        "src/research_agent/controller.py",
        "tests/test_controller.py",
        "README.md",
        ".claude/skills/material-audit/SKILL.md",
        "docs/notes.md",
    ):
        assert not policy.is_protected(root / relative), relative
        assert not policy.is_protected(relative), relative


def test_traversal_cannot_escape_detection(
    policy: ProtectedPathPolicy, root: Path
) -> None:
    """Would catch `..` segments dodging the protected-path match."""
    assert policy.is_protected(root / "src" / ".." / ".claude" / "settings.json")
    assert policy.is_protected("src/../.claude/hooks/git_guard.py")
    assert policy.is_protected("docs/../CLAUDE.md")


def test_windows_separators_and_casing_are_normalized(
    policy: ProtectedPathPolicy,
) -> None:
    """Would catch backslash paths or case tricks bypassing the check on Windows."""
    assert policy.is_protected(".claude\\settings.json")
    assert policy.is_protected(".claude\\hooks\\git_guard.py")
    assert policy.is_protected("src\\research_agent\\protected_paths.py")
    assert policy.is_protected("SRC/research_agent/PROTECTED_PATHS.PY")
    assert policy.is_protected(".CLAUDE/SETTINGS.JSON")
    assert policy.is_protected("Claude.MD")


def test_paths_outside_the_project_root_are_not_protected(
    policy: ProtectedPathPolicy, tmp_path: Path
) -> None:
    """Would catch the policy claiming authority over unrelated directories."""
    assert not policy.is_protected(tmp_path.parent / "elsewhere" / "settings.json")


def test_matched_category_is_reported(policy: ProtectedPathPolicy) -> None:
    """Would catch losing the category label future tooling reports to users."""
    assert policy.category_for(".claude/hooks/git_guard.py") == "safety_config"
    assert (
        policy.category_for("src/research_agent/protected_paths.py") == "safety_config"
    )
    assert policy.category_for("src/research_agent/cli.py") is None


def test_future_categories_can_be_added_centrally(root: Path) -> None:
    """Would catch the policy hardcoding only today's safety files."""
    policy = ProtectedPathPolicy(
        project_root=root,
        protected={
            "safety_config": DEFAULT_SAFETY_CONFIG_PATHS,
            "experiment_ledger": ("experiments/index.jsonl",),
            "holdout": ("data/holdout",),
        },
    )
    assert policy.category_for("experiments/index.jsonl") == "experiment_ledger"
    assert policy.is_protected("data/holdout/fold1/sample.wav")
    assert not policy.is_protected("data/train/sample.wav")


def test_known_categories_are_declared(policy: ProtectedPathPolicy) -> None:
    """Would catch the future AutoResearch categories disappearing from the policy."""
    for category in (
        "safety_config",
        "evaluator_source",
        "benchmark_config",
        "dataset_manifest",
        "holdout",
        "experiment_ledger",
        "production_source",
    ):
        assert category in policy.protected
