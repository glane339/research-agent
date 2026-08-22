"""Typed experiment records for future AutoResearch.

An experiment is one hypothesis → candidate change → validation → decision
cycle. This module only defines the durable record; nothing here edits
code, runs evaluators, or scores audio — evaluator/metric semantics arrive
later from an authoritative evaluator and are deliberately not encoded.
"""

from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from typing import Any

DECISIONS = ("KEEP", "REVERT", "REJECTED", "ERROR", "INCOMPLETE")
STATUSES = ("in_progress", "completed")


@dataclass(frozen=True, slots=True)
class ExperimentRecord:
    experiment_id: str
    hypothesis: str
    created_at: datetime
    parent_experiment_id: str | None = None
    finished_at: datetime | None = None
    status: str = "in_progress"
    decision: str | None = None
    baseline_sha: str | None = None
    candidate_sha: str | None = None
    evaluator_sha: str | None = None
    evaluator_config_hash: str | None = None
    dataset_id: str | None = None
    fold_id: str | None = None
    model_identity: dict[str, Any] | None = None
    files_changed: tuple[str, ...] = ()
    patch_sha256: str | None = None
    validation_commands: tuple[str, ...] = ()
    validation_outcomes: dict[str, str] = field(default_factory=dict)
    metrics: dict[str, float] = field(default_factory=dict)
    errors: tuple[str, ...] = ()
    duration_seconds: float | None = None
    notes: str = ""

    def completed(
        self,
        decision: str,
        finished_at: datetime,
        **updates: Any,
    ) -> "ExperimentRecord":
        if decision not in DECISIONS:
            raise ValueError(
                f"invalid decision {decision!r}; expected one of {DECISIONS}"
            )
        duration = (finished_at - self.created_at).total_seconds()
        return replace(
            self,
            status="completed",
            decision=decision,
            finished_at=finished_at,
            duration_seconds=duration,
            **updates,
        )

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["created_at"] = self.created_at.isoformat()
        payload["finished_at"] = (
            self.finished_at.isoformat() if self.finished_at else None
        )
        payload["files_changed"] = list(self.files_changed)
        payload["validation_commands"] = list(self.validation_commands)
        payload["errors"] = list(self.errors)
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ExperimentRecord":
        finished_raw = payload.get("finished_at")
        return cls(
            experiment_id=str(payload["experiment_id"]),
            hypothesis=str(payload["hypothesis"]),
            created_at=datetime.fromisoformat(str(payload["created_at"])),
            parent_experiment_id=payload.get("parent_experiment_id"),
            finished_at=(
                datetime.fromisoformat(str(finished_raw)) if finished_raw else None
            ),
            status=str(payload.get("status", "in_progress")),
            decision=payload.get("decision"),
            baseline_sha=payload.get("baseline_sha"),
            candidate_sha=payload.get("candidate_sha"),
            evaluator_sha=payload.get("evaluator_sha"),
            evaluator_config_hash=payload.get("evaluator_config_hash"),
            dataset_id=payload.get("dataset_id"),
            fold_id=payload.get("fold_id"),
            model_identity=payload.get("model_identity"),
            files_changed=tuple(payload.get("files_changed", ())),
            patch_sha256=payload.get("patch_sha256"),
            validation_commands=tuple(payload.get("validation_commands", ())),
            validation_outcomes=dict(payload.get("validation_outcomes", {})),
            metrics=dict(payload.get("metrics", {})),
            errors=tuple(payload.get("errors", ())),
            duration_seconds=payload.get("duration_seconds"),
            notes=str(payload.get("notes", "")),
        )
