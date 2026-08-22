"""Crash-resilient run persistence: durable state must exist before completion."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from research_agent.models import Evidence, RunState
from research_agent.persistence import (
    LEDGER_FILENAME,
    RUN_METADATA_FILENAME,
    RunPersistence,
    find_incomplete_runs,
)


def make_state(run_id: str = "run-1") -> RunState:
    return RunState(
        run_id=run_id,
        question="What is tested?",
        model="hermes3:8b",
        started_at=datetime.now(UTC),
    )


def make_evidence(evidence_id: str = "source-001") -> Evidence:
    return Evidence(
        evidence_id=evidence_id,
        original_url="https://example.com/source",
        source_url="https://redirected.example/source",
        provider="openalex",
        content="normalized evidence",
        retrieved_at=datetime.now(UTC),
        content_type="text/html",
        content_sha256=(
            "891ed395783c65282b5f51c66fe9d55ec8e5f890aef5b4537712d165b0958713"
        ),
    )


def read_run_metadata(output_dir: Path, run_id: str) -> dict[str, object]:
    path = output_dir / run_id / RUN_METADATA_FILENAME
    return json.loads(path.read_text(encoding="utf-8"))


def test_start_run_creates_durable_state_before_completion(tmp_path: Path) -> None:
    """Would catch the audit finding: nothing on disk until the run finishes."""
    persistence = RunPersistence(tmp_path, {"max_iterations": 4})
    state = make_state()

    persistence.on_run_started(state)

    metadata = read_run_metadata(tmp_path, "run-1")
    assert metadata["status"] == "running"
    assert metadata["run_id"] == "run-1"
    assert metadata["question"] == "What is tested?"
    assert metadata["started_at"]
    assert metadata["config"] == {"max_iterations": 4}


def test_events_survive_without_finalization(tmp_path: Path) -> None:
    """Would catch a crash erasing the entire event history."""
    persistence = RunPersistence(tmp_path, {})
    state = make_state()
    persistence.on_run_started(state)

    persistence.on_event({"event": "planned_queries", "queries": ["a"]})
    persistence.on_event({"event": "search_results", "query": "a", "results": []})
    # Simulated sudden failure: no finalize call ever happens.

    lines = (
        (tmp_path / "run-1" / "events.jsonl").read_text(encoding="utf-8").splitlines()
    )
    assert [json.loads(line)["event"] for line in lines] == [
        "planned_queries",
        "search_results",
    ]


def test_evidence_survives_without_finalization(tmp_path: Path) -> None:
    """Would catch retrieved evidence being lost when a run is interrupted."""
    persistence = RunPersistence(tmp_path, {})
    persistence.on_run_started(make_state())

    persistence.on_evidence(make_evidence())

    evidence_text = tmp_path / "run-1" / "evidence" / "source-001.txt"
    evidence_meta = tmp_path / "run-1" / "evidence" / "source-001.json"
    assert evidence_text.read_text(encoding="utf-8") == "normalized evidence"
    assert json.loads(evidence_meta.read_text(encoding="utf-8"))["provider"] == (
        "openalex"
    )


def test_interrupted_runs_are_detectable(tmp_path: Path) -> None:
    """Would catch incomplete runs masquerading as clean history."""
    interrupted = RunPersistence(tmp_path, {})
    interrupted.on_run_started(make_state("run-interrupted"))

    finished = RunPersistence(tmp_path, {})
    state = make_state("run-finished")
    finished.on_run_started(state)
    state.final_report = "### SOURCE-SUPPORTED FINDINGS\nA fact."
    finished.finalize(state)

    # Legacy pre-schema run directories (report + events only) must not crash
    # detection and must not be misreported as incomplete.
    legacy = tmp_path / "legacy-run"
    legacy.mkdir()
    (legacy / "report.md").write_text("old", encoding="utf-8")

    assert find_incomplete_runs(tmp_path) == ["run-interrupted"]


def test_finalize_records_completion_timing_and_relative_paths(
    tmp_path: Path,
) -> None:
    """Would catch completed runs missing timing/provenance the audit required."""
    persistence = RunPersistence(
        tmp_path,
        {"max_iterations": 4},
        provenance={"repo": {"sha": "abc123", "branch": "feat/x"}},
    )
    state = make_state()
    persistence.on_run_started(state)
    evidence = make_evidence()
    state.evidence.append(evidence)
    persistence.on_evidence(evidence)
    state.final_report = (
        "### SOURCE-SUPPORTED FINDINGS\nA fact.\n\n"
        "### SOURCES\n- https://redirected.example/source\n"
    )

    paths = persistence.finalize(state)

    metadata = read_run_metadata(tmp_path, "run-1")
    assert metadata["status"] == "completed"
    assert metadata["finished_at"]
    assert isinstance(metadata["duration_seconds"], float)
    assert metadata["repo"] == {"sha": "abc123", "branch": "feat/x"}
    assert metadata["report_file"] == "report.md"
    assert metadata["events_file"] == "events.jsonl"
    assert paths.report_path == tmp_path / "run-1" / "report.md"
    assert paths.report_path.read_text(encoding="utf-8").startswith(
        "### SOURCE-SUPPORTED FINDINGS"
    )


def test_failed_runs_are_marked_failed_not_completed(tmp_path: Path) -> None:
    """Would catch a crash-then-rerun silently presenting as clean success."""
    persistence = RunPersistence(tmp_path, {})
    state = make_state()
    persistence.on_run_started(state)

    persistence.mark_failed(state, "process interrupted")

    metadata = read_run_metadata(tmp_path, "run-1")
    assert metadata["status"] == "failed"
    assert "process interrupted" in str(metadata["errors"])
    ledger = (tmp_path / LEDGER_FILENAME).read_text(encoding="utf-8").splitlines()
    assert json.loads(ledger[-1])["status"] == "failed"


def test_ledger_appends_and_never_replaces(tmp_path: Path) -> None:
    """Would catch the run index silently rewriting history."""
    for run_id in ("run-a", "run-b"):
        persistence = RunPersistence(tmp_path, {})
        state = make_state(run_id)
        persistence.on_run_started(state)
        evidence = make_evidence()
        state.evidence.append(evidence)
        persistence.on_evidence(evidence)
        state.final_report = (
            "### SOURCE-SUPPORTED FINDINGS\nA fact.\n\n"
            "### SOURCES\n- https://redirected.example/source\n"
        )
        persistence.finalize(state)

    entries = [
        json.loads(line)
        for line in (tmp_path / LEDGER_FILENAME)
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert [entry["run_id"] for entry in entries] == ["run-a", "run-b"]
    for entry in entries:
        assert entry["status"] == "completed"
        assert entry["event_log_sha256"]
        assert entry["report_sha256"]
        assert entry["started_at"] and entry["finished_at"]


def test_a_rerun_cannot_silently_overwrite_an_existing_run(tmp_path: Path) -> None:
    """Would catch historical run state being clobbered by a duplicate run id."""
    persistence = RunPersistence(tmp_path, {})
    persistence.on_run_started(make_state("run-dup"))

    with pytest.raises(FileExistsError):
        RunPersistence(tmp_path, {}).on_run_started(make_state("run-dup"))


def test_finalize_marks_evidence_disconnected_reports_degraded(
    tmp_path: Path,
) -> None:
    """Would catch a report citing unretrieved sources persisting as a clean
    'completed' run (the audited golf-report failure)."""
    persistence = RunPersistence(tmp_path, {})
    state = make_state()
    persistence.on_run_started(state)
    state.final_report = (
        "### SOURCE-SUPPORTED FINDINGS\nGolf facts.\n\n"
        "### SOURCES\n- https://golf.example/tips\n"
    )

    persistence.finalize(state)

    metadata = read_run_metadata(tmp_path, "run-1")
    assert metadata["status"] == "degraded"
    validation = metadata["report_validation"]
    assert isinstance(validation, dict)
    assert validation["ok"] is False
    assert validation["problems"]
    ledger = json.loads(
        (tmp_path / LEDGER_FILENAME).read_text(encoding="utf-8").splitlines()[-1]
    )
    assert ledger["status"] == "degraded"


def test_abort_marks_the_current_run_failed_without_needing_state(
    tmp_path: Path,
) -> None:
    """Would catch an uncaught controller crash leaving no explicit failure
    record (the CLI has no RunState reference when run() raises)."""
    persistence = RunPersistence(tmp_path, {})
    persistence.on_run_started(make_state("run-crash"))

    persistence.abort("unexpected controller exception")

    metadata = read_run_metadata(tmp_path, "run-crash")
    assert metadata["status"] == "failed"
    assert "unexpected controller exception" in str(metadata["errors"])
    ledger = json.loads(
        (tmp_path / LEDGER_FILENAME).read_text(encoding="utf-8").splitlines()[-1]
    )
    assert ledger["run_id"] == "run-crash"
    assert ledger["status"] == "failed"


def test_evidence_manifest_hash_covers_all_evidence(tmp_path: Path) -> None:
    """Would catch the ledger not noticing evidence content changing."""
    persistence = RunPersistence(tmp_path, {})
    state = make_state()
    persistence.on_run_started(state)
    evidence = make_evidence()
    state.evidence.append(evidence)
    persistence.on_evidence(evidence)
    state.final_report = "### SOURCE-SUPPORTED FINDINGS\nA fact."
    persistence.finalize(state)

    entry = json.loads(
        (tmp_path / LEDGER_FILENAME).read_text(encoding="utf-8").splitlines()[-1]
    )
    assert entry["evidence_manifest_sha256"]
    assert entry["evidence_count"] == 1
