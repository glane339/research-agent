"""Durable, append-oriented experiment persistence and champion state.

Layout under one root directory (gitignored local state, like `outputs/`):

- `<root>/<experiment-id>/experiment.json` — the full record, written
  atomically (tmp + replace). A completed record is immutable.
- `<root>/index.jsonl` — append-only lifecycle index (one line at create,
  one at completion). Never rewritten.
- `<root>/champion.json` — pointer to the current champion experiment and
  its repository SHA, replaced atomically and only ever from a completed
  KEEP experiment.

This makes a future KEEP/REVERT loop safe to build: incomplete experiments
are detectable after a crash, history cannot be silently rewritten, and a
failed or incomplete experiment can never become champion.
"""

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .records import ExperimentRecord

INDEX_FILENAME = "index.jsonl"
CHAMPION_FILENAME = "champion.json"
RECORD_FILENAME = "experiment.json"


@dataclass(frozen=True, slots=True)
class Champion:
    experiment_id: str
    repo_sha: str | None
    updated_at: str


class ExperimentStore:
    def __init__(self, root: Path) -> None:
        self._root = root

    def create(self, record: ExperimentRecord) -> None:
        record_dir = self._root / record.experiment_id
        record_path = record_dir / RECORD_FILENAME
        if record_path.exists():
            raise FileExistsError(
                f"experiment {record.experiment_id} already exists; "
                "experiment ids are never reused"
            )
        record_dir.mkdir(parents=True, exist_ok=True)
        self._write_record(record)
        self._append_index(
            {
                "event": "experiment_created",
                "experiment_id": record.experiment_id,
                "parent_experiment_id": record.parent_experiment_id,
                "created_at": record.created_at.isoformat(),
                "status": record.status,
            }
        )

    def complete(
        self,
        experiment_id: str,
        decision: str,
        finished_at: datetime | None = None,
        **updates: Any,
    ) -> ExperimentRecord:
        record = self.load(experiment_id)
        if record.status == "completed":
            raise ValueError(
                f"experiment {experiment_id} is already completed; historical "
                "records are immutable — start a new experiment instead"
            )
        completed = record.completed(
            decision, finished_at or datetime.now(UTC), **updates
        )
        self._write_record(completed)
        self._append_index(
            {
                "event": "experiment_completed",
                "experiment_id": completed.experiment_id,
                "finished_at": (
                    completed.finished_at.isoformat() if completed.finished_at else None
                ),
                "status": completed.status,
                "decision": completed.decision,
            }
        )
        return completed

    def load(self, experiment_id: str) -> ExperimentRecord:
        record_path = self._root / experiment_id / RECORD_FILENAME
        payload = json.loads(record_path.read_text(encoding="utf-8"))
        return ExperimentRecord.from_dict(payload)

    def find_incomplete(self) -> list[str]:
        incomplete: list[str] = []
        if not self._root.is_dir():
            return incomplete
        for entry in sorted(self._root.iterdir()):
            if not (entry / RECORD_FILENAME).is_file():
                continue
            record = self.load(entry.name)
            if record.status != "completed":
                incomplete.append(entry.name)
        return incomplete

    def champion(self) -> Champion | None:
        champion_path = self._root / CHAMPION_FILENAME
        if not champion_path.is_file():
            return None
        payload = json.loads(champion_path.read_text(encoding="utf-8"))
        return Champion(
            experiment_id=str(payload["experiment_id"]),
            repo_sha=payload.get("repo_sha"),
            updated_at=str(payload.get("updated_at", "")),
        )

    def set_champion(self, experiment_id: str) -> Champion:
        record = self.load(experiment_id)
        if record.status != "completed" or record.decision != "KEEP":
            raise ValueError(
                f"experiment {experiment_id} (status={record.status}, "
                f"decision={record.decision}) cannot become champion; only a "
                "completed KEEP experiment can"
            )
        champion = Champion(
            experiment_id=experiment_id,
            repo_sha=record.candidate_sha,
            updated_at=datetime.now(UTC).isoformat(),
        )
        target = self._root / CHAMPION_FILENAME
        temporary = self._root / (CHAMPION_FILENAME + ".tmp")
        temporary.write_text(
            json.dumps(
                {
                    "experiment_id": champion.experiment_id,
                    "repo_sha": champion.repo_sha,
                    "updated_at": champion.updated_at,
                },
                sort_keys=True,
            ),
            encoding="utf-8",
        )
        os.replace(temporary, target)
        self._append_index(
            {
                "event": "champion_updated",
                "experiment_id": champion.experiment_id,
                "repo_sha": champion.repo_sha,
                "updated_at": champion.updated_at,
            }
        )
        return champion

    def _write_record(self, record: ExperimentRecord) -> None:
        record_dir = self._root / record.experiment_id
        target = record_dir / RECORD_FILENAME
        temporary = record_dir / (RECORD_FILENAME + ".tmp")
        temporary.write_text(
            json.dumps(record.to_dict(), sort_keys=True), encoding="utf-8"
        )
        os.replace(temporary, target)

    def _append_index(self, entry: dict[str, Any]) -> None:
        self._root.mkdir(parents=True, exist_ok=True)
        with (self._root / INDEX_FILENAME).open("a", encoding="utf-8") as index_file:
            index_file.write(json.dumps(entry, sort_keys=True) + "\n")
            index_file.flush()
            os.fsync(index_file.fileno())
