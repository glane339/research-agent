"""Best-effort provenance capture for research runs.

Records which controller code a run executed under. Failures degrade to
None fields — provenance capture must never break a research run.
"""

import subprocess
from pathlib import Path


def collect_repo_identity(cwd: Path | None = None) -> dict[str, str | None]:
    return {
        "sha": _git_output(cwd, "rev-parse", "HEAD"),
        "branch": _git_output(cwd, "rev-parse", "--abbrev-ref", "HEAD"),
    }


def _git_output(cwd: Path | None, *args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(cwd or Path.cwd()), *args],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    output = result.stdout.strip()
    return output or None
