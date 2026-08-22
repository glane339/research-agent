"""Stop hook: deterministic reminder to validate Python edits before finishing.

Reads the Claude Code Stop JSON payload from stdin. Scans the tail of the
session transcript for Edit/Write calls touching `.py` files that were not
followed by a pytest/ruff/basedpyright invocation. If any are found, blocks
the stop (exit 2) with a reminder. This is a heuristic, not a guarantee: it
only checks whether a validation command ran after the last Python edit, not
whether it passed. `stop_hook_active` is checked first to avoid looping if
the reminder is ignored.
"""

import json
import sys
from collections import deque

TRANSCRIPT_TAIL_LINES = 400
VALIDATION_MARKERS = ("pytest", "ruff", "basedpyright")


def read_input() -> dict:
    try:
        return json.load(sys.stdin)
    except Exception:
        return {}


def tail_lines(path: str, count: int) -> list[str]:
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return list(deque(handle, maxlen=count))
    except OSError:
        return []


def needs_validation(lines: list[str]) -> bool:
    pending = False
    for line in lines:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("type") != "assistant":
            continue
        content = (entry.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            name = block.get("name", "")
            tool_input = block.get("input") or {}
            if name in ("Edit", "Write"):
                file_path = tool_input.get("file_path", "")
                if isinstance(file_path, str) and file_path.endswith(".py"):
                    pending = True
            elif name in ("Bash", "PowerShell"):
                command = str(tool_input.get("command", "")).lower()
                if any(marker in command for marker in VALIDATION_MARKERS):
                    pending = False
    return pending


def main() -> None:
    data = read_input()
    if data.get("stop_hook_active"):
        sys.exit(0)

    transcript_path = data.get("transcript_path", "")
    if not transcript_path:
        sys.exit(0)

    lines = tail_lines(transcript_path, TRANSCRIPT_TAIL_LINES)
    if needs_validation(lines):
        print(
            "You edited Python source without running pytest/ruff/basedpyright "
            "afterward. Run the project's validation commands before finishing "
            "(see .claude/rules/testing.md), or explain why validation doesn't "
            "apply this turn.",
            file=sys.stderr,
        )
        sys.exit(2)

    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(0)
