"""Crash-resilient, incremental persistence for research runs.

The audit found that a whole run lived in memory until `controller.run()`
returned, so any crash erased all history. This module writes durable state
at run start, appends events and evidence as they happen, and finalizes
atomically:

- `outputs/<run-id>/run.json` — run metadata, written atomically
  (tmp + replace); status is `running` until finalize/mark_failed, so an
  interrupted run stays identifiable as incomplete.
- `outputs/<run-id>/events.jsonl` — appended and flushed per event.
- `outputs/<run-id>/evidence/*` — each evidence item written the moment it
  is captured.
- `outputs/runs-index.jsonl` — an append-only ledger of finished (completed,
  degraded, or failed) runs with content hashes, kept outside the run
  directories it attests. This is tamper-evidence against accidental or
  ordinary rewriting, not a cryptographic root of trust.
"""

import json
import os
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from .models import Evidence, RunState
from .reporting import RunOutputPaths, render_report, validate_report

RUN_METADATA_FILENAME = "run.json"
EVENTS_FILENAME = "events.jsonl"
LEDGER_FILENAME = "runs-index.jsonl"


def _json_default(value: object) -> str:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"cannot serialize {type(value).__name__}")


def _dumps(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, default=_json_default)


def write_evidence_files(evidence: Evidence, run_dir: Path) -> None:
    """Persist one evidence item (text body + metadata sidecar) immediately."""
    evidence_dir = run_dir / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    relative_text_path = Path("evidence") / f"{evidence.evidence_id}.txt"
    content_bytes = evidence.content.encode("utf-8")
    if evidence.content_sha256 != sha256(content_bytes).hexdigest():
        raise ValueError("evidence hash does not match its persisted UTF-8 content")
    (run_dir / relative_text_path).write_bytes(content_bytes)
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


class RunPersistence:
    """Observer wired into the controller; owns all on-disk run state."""

    def __init__(
        self,
        output_dir: Path,
        config: dict[str, Any],
        provenance: dict[str, Any] | None = None,
    ) -> None:
        self._output_dir = output_dir
        self._config = config
        self._provenance = provenance or {}
        self._run_dir: Path | None = None
        self._metadata: dict[str, Any] = {}

    def on_run_started(self, state: RunState) -> None:
        run_dir = self._output_dir / state.run_id
        metadata_path = run_dir / RUN_METADATA_FILENAME
        if metadata_path.exists():
            raise FileExistsError(
                f"run {state.run_id} already has persisted state; "
                "a rerun must be a new run, not an overwrite"
            )
        run_dir.mkdir(parents=True, exist_ok=True)
        self._run_dir = run_dir
        self._metadata = {
            "run_id": state.run_id,
            "question": state.question,
            "model": state.model,
            "status": "running",
            "started_at": state.started_at.isoformat(),
            "config": self._config,
            "report_file": "report.md",
            "events_file": EVENTS_FILENAME,
            "evidence_dir": "evidence",
            **self._provenance,
        }
        self._write_metadata()

    def on_event(self, event: dict[str, Any]) -> None:
        with (self._require_run_dir() / EVENTS_FILENAME).open(
            "a", encoding="utf-8"
        ) as log_file:
            log_file.write(_dumps(event) + "\n")
            log_file.flush()
            os.fsync(log_file.fileno())

    def on_evidence(self, evidence: Evidence) -> None:
        write_evidence_files(evidence, self._require_run_dir())

    def finalize(self, state: RunState, status: str | None = None) -> RunOutputPaths:
        run_dir = self._require_run_dir()
        validation = validate_report(state)
        if status is None:
            status = "completed" if validation.ok and not state.errors else "degraded"
        report_path = run_dir / "report.md"
        report_path.write_text(render_report(state), encoding="utf-8")
        finished_at = state.finished_at or datetime.now(UTC)
        duration = (finished_at - state.started_at).total_seconds()
        self.on_event(
            {
                "event": "run_completed",
                "run_id": state.run_id,
                "question": state.question,
                "model": state.model,
                "status": status,
                "config": self._config,
                "iterations": state.iterations,
                "tool_calls": state.tool_calls,
                "retrieved_source_urls": [item.source_url for item in state.evidence],
                "errors": state.errors,
                "started_at": state.started_at.isoformat(),
                "finished_at": finished_at.isoformat(),
                "duration_seconds": duration,
                "report_file": "report.md",
                "events_file": EVENTS_FILENAME,
            }
        )
        self._metadata.update(
            {
                "status": status,
                "finished_at": finished_at.isoformat(),
                "duration_seconds": duration,
                "errors": state.errors,
                "iterations": state.iterations,
                "tool_calls": state.tool_calls,
                "report_validation": {
                    "ok": validation.ok,
                    "problems": list(validation.problems),
                },
            }
        )
        self._write_metadata()
        self._append_ledger_entry(state, status, finished_at, duration)
        return RunOutputPaths(
            report_path=report_path, log_path=run_dir / EVENTS_FILENAME
        )

    def mark_failed(self, state: RunState, error: str) -> None:
        self._require_run_dir()
        finished_at = state.finished_at or datetime.now(UTC)
        duration = (finished_at - state.started_at).total_seconds()
        errors = [*state.errors, error]
        self.on_event({"event": "run_failed", "run_id": state.run_id, "error": error})
        self._metadata.update(
            {
                "status": "failed",
                "finished_at": finished_at.isoformat(),
                "duration_seconds": duration,
                "errors": errors,
            }
        )
        self._write_metadata()
        self._append_ledger_entry(state, "failed", finished_at, duration)

    def abort(self, error: str) -> None:
        """Mark the current run failed when no RunState is available (an
        uncaught exception escaped the controller)."""
        self._require_run_dir()
        finished_at = datetime.now(UTC)
        started_at = datetime.fromisoformat(str(self._metadata["started_at"]))
        duration = (finished_at - started_at).total_seconds()
        errors = [*self._metadata.get("errors", []), error]
        self.on_event(
            {
                "event": "run_failed",
                "run_id": self._metadata["run_id"],
                "error": error,
            }
        )
        self._metadata.update(
            {
                "status": "failed",
                "finished_at": finished_at.isoformat(),
                "duration_seconds": duration,
                "errors": errors,
            }
        )
        self._write_metadata()
        run_dir = self._require_run_dir()
        entry = {
            "run_id": self._metadata["run_id"],
            "parent_run_id": self._provenance.get("parent_run_id"),
            "run_dir": str(self._metadata["run_id"]),
            "question": self._metadata.get("question"),
            "status": "failed",
            "started_at": self._metadata["started_at"],
            "finished_at": finished_at.isoformat(),
            "duration_seconds": duration,
            "model": self._provenance.get("model_identity")
            or {"provider": "ollama", "name": self._metadata.get("model")},
            "repo_sha": (self._provenance.get("repo") or {}).get("sha"),
            "event_log_sha256": _file_sha256(run_dir / EVENTS_FILENAME),
            "report_sha256": _file_sha256(run_dir / "report.md"),
            "evidence_manifest_sha256": None,
            "evidence_count": None,
            "errors": errors,
        }
        self._write_ledger_line(entry)

    def _require_run_dir(self) -> Path:
        if self._run_dir is None:
            raise RuntimeError("on_run_started must be called before other events")
        return self._run_dir

    def _write_metadata(self) -> None:
        run_dir = self._require_run_dir()
        target = run_dir / RUN_METADATA_FILENAME
        temporary = run_dir / (RUN_METADATA_FILENAME + ".tmp")
        temporary.write_text(_dumps(self._metadata), encoding="utf-8")
        os.replace(temporary, target)

    def _append_ledger_entry(
        self, state: RunState, status: str, finished_at: datetime, duration: float
    ) -> None:
        run_dir = self._require_run_dir()
        events_path = run_dir / EVENTS_FILENAME
        report_path = run_dir / "report.md"
        evidence_manifest = "\n".join(
            f"{item.evidence_id}:{item.content_sha256}"
            for item in sorted(state.evidence, key=lambda item: item.evidence_id)
        )
        entry = {
            "run_id": state.run_id,
            "parent_run_id": self._provenance.get("parent_run_id"),
            "run_dir": state.run_id,
            "question": state.question,
            "status": status,
            "started_at": state.started_at.isoformat(),
            "finished_at": finished_at.isoformat(),
            "duration_seconds": duration,
            "model": self._provenance.get("model_identity")
            or {"provider": "ollama", "name": state.model},
            "repo_sha": (self._provenance.get("repo") or {}).get("sha"),
            "event_log_sha256": _file_sha256(events_path),
            "report_sha256": _file_sha256(report_path),
            "evidence_manifest_sha256": sha256(
                evidence_manifest.encode("utf-8")
            ).hexdigest(),
            "evidence_count": len(state.evidence),
            "errors": state.errors,
        }
        self._write_ledger_line(entry)

    def _write_ledger_line(self, entry: dict[str, Any]) -> None:
        ledger_path = self._output_dir / LEDGER_FILENAME
        with ledger_path.open("a", encoding="utf-8") as ledger_file:
            ledger_file.write(_dumps(entry) + "\n")
            ledger_file.flush()
            os.fsync(ledger_file.fileno())


def _file_sha256(path: Path) -> str | None:
    try:
        return sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def find_incomplete_runs(output_dir: Path) -> list[str]:
    """Run ids whose persisted status is still `running` (crashed/interrupted).

    Legacy run directories from before this schema (no run.json) are skipped:
    they cannot be classified, and historical evidence is never rewritten.
    """
    incomplete: list[str] = []
    if not output_dir.is_dir():
        return incomplete
    for entry in sorted(output_dir.iterdir()):
        metadata_path = entry / RUN_METADATA_FILENAME
        if not metadata_path.is_file():
            continue
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            incomplete.append(entry.name)
            continue
        if metadata.get("status") == "running":
            incomplete.append(entry.name)
    return incomplete
