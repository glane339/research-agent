"""Durable experiment records and champion state for future AutoResearch.

This is deliberately only the state foundation: no candidate editing, no
evaluator execution, no autonomous loop.
"""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from research_agent.experiments import (
    CHAMPION_FILENAME,
    INDEX_FILENAME,
    ExperimentRecord,
    ExperimentStore,
)
from research_agent.protected_paths import (
    DEFAULT_SAFETY_CONFIG_PATHS,
    ProtectedPathPolicy,
)


def make_record(experiment_id: str = "exp-001") -> ExperimentRecord:
    return ExperimentRecord(
        experiment_id=experiment_id,
        hypothesis="Sharper onset envelope improves precision",
        created_at=datetime.now(UTC),
        baseline_sha="a" * 40,
    )


@pytest.fixture
def store(tmp_path: Path) -> ExperimentStore:
    return ExperimentStore(tmp_path / "experiments")


def test_new_experiment_persists_and_reloads(store: ExperimentStore) -> None:
    record = make_record()

    store.create(record)

    loaded = store.load("exp-001")
    assert loaded.experiment_id == "exp-001"
    assert loaded.hypothesis == record.hypothesis
    assert loaded.status == "in_progress"
    assert loaded.decision is None


def test_duplicate_experiment_ids_are_rejected(store: ExperimentStore) -> None:
    store.create(make_record())

    with pytest.raises(FileExistsError):
        store.create(make_record())


def test_incomplete_experiments_are_detectable(store: ExperimentStore) -> None:
    store.create(make_record("exp-001"))
    store.create(make_record("exp-002"))
    store.complete("exp-002", decision="REVERT")

    assert store.find_incomplete() == ["exp-001"]


def test_complete_keep_and_revert_records(store: ExperimentStore) -> None:
    store.create(make_record("exp-keep"))
    store.create(make_record("exp-revert"))

    store.complete(
        "exp-keep",
        decision="KEEP",
        candidate_sha="b" * 40,
        metrics={"f1": 0.91},
        validation_outcomes={"uv run pytest -q": "passed"},
    )
    store.complete("exp-revert", decision="REVERT", errors=("regression on fold",))

    keep = store.load("exp-keep")
    assert keep.status == "completed"
    assert keep.decision == "KEEP"
    assert keep.metrics == {"f1": 0.91}
    assert keep.finished_at is not None
    revert = store.load("exp-revert")
    assert revert.decision == "REVERT"
    assert "regression on fold" in revert.errors


def test_invalid_decisions_are_rejected(store: ExperimentStore) -> None:
    store.create(make_record())

    with pytest.raises(ValueError):
        store.complete("exp-001", decision="SHIP_IT")


def test_completed_records_cannot_be_silently_overwritten(
    store: ExperimentStore,
) -> None:
    store.create(make_record())
    store.complete("exp-001", decision="KEEP", candidate_sha="b" * 40)

    with pytest.raises(ValueError):
        store.complete("exp-001", decision="REVERT")


def test_index_is_append_only_across_lifecycle(
    store: ExperimentStore, tmp_path: Path
) -> None:
    store.create(make_record())
    store.complete("exp-001", decision="KEEP", candidate_sha="b" * 40)

    index = (
        (tmp_path / "experiments" / INDEX_FILENAME)
        .read_text(encoding="utf-8")
        .splitlines()
    )
    assert len(index) == 2  # one created line, one completed line


def test_champion_updates_only_from_completed_keep(store: ExperimentStore) -> None:
    store.create(make_record("exp-001"))
    store.complete("exp-001", decision="KEEP", candidate_sha="b" * 40)

    store.set_champion("exp-001")

    champion = store.champion()
    assert champion is not None
    assert champion.experiment_id == "exp-001"
    assert champion.repo_sha == "b" * 40


def test_incomplete_experiment_cannot_become_champion(
    store: ExperimentStore,
) -> None:
    store.create(make_record("exp-open"))

    with pytest.raises(ValueError):
        store.set_champion("exp-open")
    assert store.champion() is None


def test_failed_or_reverted_experiment_cannot_replace_champion(
    store: ExperimentStore,
) -> None:
    store.create(make_record("exp-good"))
    store.complete("exp-good", decision="KEEP", candidate_sha="b" * 40)
    store.set_champion("exp-good")

    for decision in ("REVERT", "REJECTED", "ERROR", "INCOMPLETE"):
        exp_id = f"exp-{decision.lower()}"
        store.create(make_record(exp_id))
        store.complete(exp_id, decision=decision)
        with pytest.raises(ValueError):
            store.set_champion(exp_id)

    champion = store.champion()
    assert champion is not None
    assert champion.experiment_id == "exp-good"


def test_state_survives_a_store_reload(tmp_path: Path) -> None:
    first = ExperimentStore(tmp_path / "experiments")
    first.create(make_record("exp-001"))
    first.complete("exp-001", decision="KEEP", candidate_sha="b" * 40)
    first.set_champion("exp-001")

    second = ExperimentStore(tmp_path / "experiments")

    assert second.load("exp-001").decision == "KEEP"
    champion = second.champion()
    assert champion is not None
    assert champion.experiment_id == "exp-001"
    assert second.find_incomplete() == []


def test_store_state_can_be_protected_by_the_central_policy(
    tmp_path: Path,
) -> None:
    """Would catch the experiment ledger not being representable as a
    protected path for future AutoResearch write confinement."""
    policy = ProtectedPathPolicy(
        project_root=tmp_path,
        protected={
            "safety_config": DEFAULT_SAFETY_CONFIG_PATHS,
            "experiment_ledger": (
                f"experiments/{INDEX_FILENAME}",
                f"experiments/{CHAMPION_FILENAME}",
            ),
        },
    )

    assert policy.is_protected(f"experiments/{INDEX_FILENAME}")
    assert policy.category_for(f"experiments/{CHAMPION_FILENAME}") == (
        "experiment_ledger"
    )
    assert not policy.is_protected("experiments/exp-001/notes.md")
