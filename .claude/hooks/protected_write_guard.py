"""PreToolUse hook: deny model-driven writes to safety-critical project files.

Reads the Claude Code PreToolUse JSON payload from stdin. Applies to the
Edit/Write/NotebookEdit file-mutation tools. Consults the central
protected-path policy in `src/research_agent/protected_paths.py` — the one
place protected paths are declared — and denies writes into any protected
path (`.claude/settings.json`, `.claude/hooks/**`, `.claude/rules/**`,
`CLAUDE.md`, plus whatever future categories the policy declares).

If the central policy module cannot be loaded, the hook falls back to a
minimal built-in copy of the safety-config list and still denies those —
failing open on the core safety files would defeat the point of the guard.
For anything else it fails open, matching the other hooks.

Scope and honesty: like the git guard, this is BEST-EFFORT DEFENSE IN
DEPTH, not an isolation boundary. It sees only the file tools it matches;
it cannot stop a shell command from writing the same file, and any hook the
same agent session could influence is not a final trust boundary. Unattended
AutoResearch requires OS/container/filesystem-level write confinement.
"""

import importlib.util
import json
import os
import sys
from pathlib import Path, PurePath

FALLBACK_PROTECTED = (
    ".claude/settings.json",
    ".claude/settings.local.json",
    ".claude/hooks",
    ".claude/rules",
    "CLAUDE.md",
    "src/research_agent/protected_paths.py",
)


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


def load_central_category(project_root: Path, target: str) -> str | None:
    module_path = project_root / "src" / "research_agent" / "protected_paths.py"
    spec = importlib.util.spec_from_file_location("protected_paths", module_path)
    if spec is None or spec.loader is None:
        raise ImportError(str(module_path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    policy = module.default_policy(project_root)
    return policy.category_for(target)


def fallback_category(project_root: Path, target: str) -> str | None:
    candidate = target.replace("\\", "/")
    if not PurePath(candidate).is_absolute():
        candidate = os.path.join(str(project_root), candidate)
    normalized = os.path.normpath(candidate).casefold()
    root = os.path.normpath(str(project_root)).casefold()
    try:
        relative = PurePath(normalized).relative_to(root)
    except ValueError:
        return None
    for entry in FALLBACK_PROTECTED:
        entry_parts = PurePath(entry.casefold()).parts
        if relative.parts[: len(entry_parts)] == entry_parts:
            return "safety_config"
    return None


def main() -> None:
    data = read_input()
    tool_name = data.get("tool_name", "")
    if tool_name not in ("Edit", "Write", "NotebookEdit"):
        sys.exit(0)

    tool_input = data.get("tool_input") or {}
    target = tool_input.get(
        "notebook_path" if tool_name == "NotebookEdit" else "file_path", ""
    )
    if not target or not isinstance(target, str):
        sys.exit(0)

    project_root = Path(
        os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
    )

    try:
        category = load_central_category(project_root, target)
    except Exception:
        category = fallback_category(project_root, target)

    if category is not None:
        deny(
            f"`{target}` is a protected {category} path (see "
            "src/research_agent/protected_paths.py). Safety hooks, rules, "
            "settings, and CLAUDE.md must be changed by the user, not by "
            "automated edits. Explain the change you want and ask the user "
            "to make it or explicitly authorize it."
        )

    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(0)
