"""Central protected-path policy.

One place declares which repository paths automated tooling (Claude Code
write hooks today, a future AutoResearch experiment controller later) must
never mutate. Hooks and controller code consult this module instead of
scattering their own path lists.

This is defense-in-depth, not a trust boundary: a policy enforced by code
the same agent can influence cannot substitute for OS/container-level write
confinement. See `.claude/rules/git.md` for the enforcement caveats.
"""

import os
from dataclasses import dataclass
from pathlib import Path, PurePath

# Repo-relative POSIX-style entries. A file entry matches exactly; a
# directory entry matches itself and everything beneath it.
DEFAULT_SAFETY_CONFIG_PATHS: tuple[str, ...] = (
    ".claude/settings.json",
    ".claude/settings.local.json",
    ".claude/hooks",
    ".claude/rules",
    "CLAUDE.md",
    "src/research_agent/protected_paths.py",
)

# Categories future AutoResearch will populate (evaluator source, dataset
# manifests, holdout data, the experiment ledger, production source). They
# are declared now, empty, so adding paths later is a data change here — not
# new checking code somewhere else.
KNOWN_CATEGORIES: tuple[str, ...] = (
    "safety_config",
    "evaluator_source",
    "scorer",
    "benchmark_config",
    "dataset_manifest",
    "holdout",
    "experiment_ledger",
    "production_source",
)


def _normalized_parts(entry: str) -> tuple[str, ...]:
    return tuple(part.casefold() for part in PurePath(entry.replace("\\", "/")).parts)


@dataclass(frozen=True)
class ProtectedPathPolicy:
    """Answers "may automated tooling write to this path?" for one project root.

    Matching is case-insensitive and separator-agnostic because the primary
    deployment target is a case-insensitive Windows filesystem; `..` segments
    are resolved before matching so traversal cannot dodge an entry.
    """

    project_root: Path
    protected: dict[str, tuple[str, ...]]

    def category_for(self, path: str | Path) -> str | None:
        relative = self._relative_parts(path)
        if relative is None:
            return None
        for category, entries in self.protected.items():
            for entry in entries:
                entry_parts = _normalized_parts(entry)
                if relative[: len(entry_parts)] == entry_parts:
                    return category
        return None

    def is_protected(self, path: str | Path) -> bool:
        return self.category_for(path) is not None

    def _relative_parts(self, path: str | Path) -> tuple[str, ...] | None:
        candidate = str(path).replace("\\", "/")
        if not PurePath(candidate).is_absolute():
            candidate = os.path.join(str(self.project_root), candidate)
        normalized = Path(os.path.normpath(candidate))
        root = Path(os.path.normpath(str(self.project_root)))
        try:
            relative = normalized.relative_to(root)
        except ValueError:
            root_folded = Path(str(root).casefold())
            try:
                relative = Path(str(normalized).casefold()).relative_to(root_folded)
            except ValueError:
                return None
        return tuple(part.casefold() for part in relative.parts)


def default_policy(project_root: Path) -> ProtectedPathPolicy:
    return ProtectedPathPolicy(
        project_root=project_root,
        protected={
            category: DEFAULT_SAFETY_CONFIG_PATHS if category == "safety_config" else ()
            for category in KNOWN_CATEGORIES
        },
    )
