"""Markdown reports and JSONL provenance output."""

import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any

from .models import RunState

REQUIRED_SECTIONS = (
    "SOURCE-SUPPORTED FINDINGS",
    "INFERENCE",
    "UNKNOWNS / UNCERTAINTIES",
    "RECOMMENDED NEXT INVESTIGATIONS",
)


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
    state: RunState, output_dir: Path, config: dict[str, Any]
) -> RunOutputPaths:
    run_dir = output_dir / state.run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    paths = RunOutputPaths(
        report_path=run_dir / "report.md", log_path=run_dir / "events.jsonl"
    )
    _write_evidence(state, run_dir)
    paths.report_path.write_text(render_report(state), encoding="utf-8")
    completion = {
        "event": "run_completed",
        "run_id": state.run_id,
        "question": state.question,
        "model": state.model,
        "config": config,
        "iterations": state.iterations,
        "tool_calls": state.tool_calls,
        "retrieved_source_urls": [item.source_url for item in state.evidence],
        "errors": state.errors,
        "report_path": str(paths.report_path),
        "log_path": str(paths.log_path),
    }
    with paths.log_path.open("w", encoding="utf-8") as log_file:
        for event in [*state.events, completion]:
            log_file.write(
                json.dumps(event, sort_keys=True, default=_json_default) + "\n"
            )
    return paths


def _write_evidence(state: RunState, run_dir: Path) -> None:
    evidence_dir = run_dir / "evidence"
    for evidence in state.evidence:
        evidence_dir.mkdir(parents=True, exist_ok=True)
        relative_text_path = Path("evidence") / f"{evidence.evidence_id}.txt"
        text_path = run_dir / relative_text_path
        content_bytes = evidence.content.encode("utf-8")
        if evidence.content_sha256 != sha256(content_bytes).hexdigest():
            raise ValueError("evidence hash does not match its persisted UTF-8 content")
        text_path.write_bytes(content_bytes)
        metadata_path = evidence_dir / f"{evidence.evidence_id}.json"
        metadata_path.write_text(
            json.dumps(
                {
                    "evidence_id": evidence.evidence_id,
                    "original_url": evidence.original_url,
                    "final_url": evidence.source_url,
                    "provider": evidence.provider,
                    "content_type": evidence.content_type,
                    "retrieved_at": evidence.retrieved_at.isoformat(),
                    "text_file": str(relative_text_path).replace("\\", "/"),
                    "utf8_byte_length": len(content_bytes),
                    "character_length": len(evidence.content),
                    "content_sha256": evidence.content_sha256,
                },
                sort_keys=True,
            ),
            encoding="utf-8",
        )


def _json_default(value: object) -> str:
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"cannot serialize {type(value).__name__}")
