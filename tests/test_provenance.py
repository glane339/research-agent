"""Best-effort repository identity capture for run provenance."""

import subprocess
from pathlib import Path

from research_agent.provenance import collect_repo_identity


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_repo_identity_reports_sha_and_branch(tmp_path: Path) -> None:
    """Would catch runs losing the controller-code identity they ran under."""
    _git(tmp_path, "init", "--initial-branch=trunk")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    _git(tmp_path, "config", "user.name", "Test")
    (tmp_path / "file.txt").write_text("x", encoding="utf-8")
    _git(tmp_path, "add", "file.txt")
    _git(tmp_path, "commit", "-m", "initial")

    identity = collect_repo_identity(tmp_path)

    assert identity["branch"] == "trunk"
    sha = identity["sha"]
    assert isinstance(sha, str) and len(sha) == 40


def test_repo_identity_degrades_gracefully_outside_a_repository(
    tmp_path: Path,
) -> None:
    """Would catch provenance capture crashing runs on a non-repo checkout."""
    plain = tmp_path / "plain"
    plain.mkdir()

    identity = collect_repo_identity(plain)

    assert identity == {"sha": None, "branch": None}
