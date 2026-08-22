"""Experiment-state foundation for future AutoResearch (records + store)."""

from .records import DECISIONS, STATUSES, ExperimentRecord
from .store import (
    CHAMPION_FILENAME,
    INDEX_FILENAME,
    RECORD_FILENAME,
    Champion,
    ExperimentStore,
)

__all__ = [
    "CHAMPION_FILENAME",
    "DECISIONS",
    "INDEX_FILENAME",
    "RECORD_FILENAME",
    "STATUSES",
    "Champion",
    "ExperimentRecord",
    "ExperimentStore",
]
