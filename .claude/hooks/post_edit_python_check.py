"""PostToolUse hook: fast ruff feedback after editing a single Python file.

Reads the Claude Code PostToolUse JSON payload from stdin. Applies only to
Edit/Write on a `.py` file. Runs `uv run ruff check` on just that file (not
the whole project, not the test suite) and surfaces issues via stderr so
Claude sees them immediately. Fails open on any error, missing tool, or
timeout — this is fast feedback, not a gate.
"""

import json
import os
import subprocess
import sys


def read_input() -> dict:
    try:
        return json.load(sys.stdin)
    except Exception:
        return {}


def main() -> None:
    data = read_input()
    tool_name = data.get("tool_name", "")
    if tool_name not in ("Edit", "Write"):
        sys.exit(0)

    tool_input = data.get("tool_input") or {}
    file_path = tool_input.get("file_path", "")
    if not isinstance(file_path, str) or not file_path.endswith(".py"):
        sys.exit(0)
    if not os.path.isfile(file_path):
        sys.exit(0)

    project_dir = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()

    try:
        result = subprocess.run(
            [
                "uv",
                "run",
                "ruff",
                "check",
                "--quiet",
                "--output-format=concise",
                file_path,
            ],
            cwd=project_dir,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except Exception:
        sys.exit(0)

    if result.returncode != 0 and result.stdout.strip():
        print(
            f"ruff found issues in {file_path}:\n{result.stdout.strip()}",
            file=sys.stderr,
        )
        sys.exit(2)

    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(0)
