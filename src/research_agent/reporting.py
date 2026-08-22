"""Markdown reports and JSONL provenance output."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .models import RunState
from .ollama import detect_tool_shaped_content

REQUIRED_SECTIONS = (
    "SOURCE-SUPPORTED FINDINGS",
    "INFERENCE",
    "UNKNOWNS / UNCERTAINTIES",
    "RECOMMENDED NEXT INVESTIGATIONS",
)

# Emitted by the controller's fallback report; a report containing it is
# already accounted for by state.errors and needs no extra validation flags.
FALLBACK_MARKER = "No final model report was available."

_URL_PATTERN = re.compile(r"https?://[^\s\)\]>]+")


@dataclass(frozen=True, slots=True)
class ReportValidation:
    ok: bool
    problems: tuple[str, ...]


def _cited_source_urls(report: str) -> list[str]:
    marker = "### SOURCES"
    start = report.find(marker)
    if start == -1:
        return []
    section = report[start + len(marker) :]
    next_heading = section.find("\n### ")
    if next_heading != -1:
        section = section[:next_heading]
    return [match.rstrip(".,;:") for match in _URL_PATTERN.findall(section)]


def validate_report(state: RunState) -> ReportValidation:
    """Deterministic report/evidence correspondence check.

    This is not semantic truth verification: it only confirms that cited
    sources were actually retrieved, that a non-fallback report has at least
    one piece of persisted evidence behind it, and that the report body is
    not a malformed tool call. A run failing any check is degraded, never a
    clean success.
    """
    problems: list[str] = []
    report = state.final_report.strip()
    if detect_tool_shaped_content(report):
        return ReportValidation(
            False, ("final report is a malformed tool call emitted as text",)
        )
    retrieved_urls = {item.source_url for item in state.evidence} | {
        item.original_url for item in state.evidence
    }
    for url in _cited_source_urls(report):
        if url not in retrieved_urls:
            problems.append(f"cited source was never retrieved: {url}")
    is_fallback = not report or FALLBACK_MARKER in report
    if not is_fallback and not state.evidence:
        problems.append("report is supported by no retrieved evidence")
    return ReportValidation(not problems, tuple(problems))


@dataclass(frozen=True, slots=True)
class RunOutputPaths:
    report_path: Path
    log_path: Path


def render_report(state: RunState) -> str:
    report = state.final_report.strip() or "No final model report was produced."
    for section in REQUIRED_SECTIONS:
        if f"### {section}" not in report:
            report += f"\n\n### {section}\nNot available from this run."
    if "### SOURCES" not in report:
        sources = "\n".join(f"- {evidence.source_url}" for evidence in state.evidence)
        report += f"\n\n### SOURCES\nRecorded retrieved source URLs:\n{sources or '- No sources retrieved.'}\n"
    return report


def write_run_outputs(
    state: RunState,
    output_dir: Path,
    config: dict[str, Any],
    provenance: dict[str, Any] | None = None,
) -> RunOutputPaths:
    """Persist a fully in-memory run in one shot.

    Thin wrapper over `RunPersistence` (the incremental, crash-resilient
    path the CLI uses) so both flows share one on-disk format.
    """
    from .persistence import RunPersistence

    persistence = RunPersistence(output_dir, config, provenance=provenance)
    persistence.on_run_started(state)
    for event in state.events:
        persistence.on_event(event)
    for evidence in state.evidence:
        persistence.on_evidence(evidence)
    return persistence.finalize(state)
