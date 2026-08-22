import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from research_agent.models import Evidence, RunState
from research_agent.reporting import render_report, validate_report, write_run_outputs


def _evidence(url: str = "https://example.com/source") -> Evidence:
    return Evidence(
        evidence_id="source-001",
        original_url=url,
        source_url=url,
        provider="openalex",
        content="body",
        retrieved_at=datetime.now(UTC),
        content_type="text/html",
        content_sha256=sha256(b"body").hexdigest(),
    )


def test_report_citing_retrieved_evidence_validates_clean() -> None:
    state = RunState(
        run_id="r",
        question="q",
        model="m",
        started_at=datetime.now(UTC),
        evidence=[_evidence()],
        final_report=(
            "### SOURCE-SUPPORTED FINDINGS\nA fact.\n\n"
            "### SOURCES\n- https://example.com/source\n"
        ),
    )

    validation = validate_report(state)

    assert validation.ok
    assert validation.problems == ()


def test_report_citing_unretrieved_sources_is_flagged() -> None:
    """Would catch the audited golf-report case: cited sources that were
    never retrieved still passing every structural check."""
    state = RunState(
        run_id="r",
        question="musical onset detection",
        model="m",
        started_at=datetime.now(UTC),
        evidence=[_evidence("https://example.com/real")],
        final_report=(
            "### SOURCE-SUPPORTED FINDINGS\nGolf swing timing improves.\n\n"
            "### SOURCES\n- https://golf.example/swing-tips\n"
        ),
    )

    validation = validate_report(state)

    assert not validation.ok
    assert any("golf.example/swing-tips" in problem for problem in validation.problems)


def test_non_fallback_report_without_any_evidence_is_flagged() -> None:
    """Would catch a 'completed' report supported by zero persisted sources."""
    state = RunState(
        run_id="r",
        question="q",
        model="m",
        started_at=datetime.now(UTC),
        final_report="### SOURCE-SUPPORTED FINDINGS\nA confident claim.\n",
    )

    validation = validate_report(state)

    assert not validation.ok
    assert any("no retrieved evidence" in problem for problem in validation.problems)


def test_fallback_report_is_not_double_flagged() -> None:
    """The fallback report already marks the run degraded via state.errors;
    validation should not invent additional problems for it."""
    state = RunState(
        run_id="r",
        question="q",
        model="m",
        started_at=datetime.now(UTC),
        errors=["model error: unavailable"],
        final_report=(
            "### SOURCE-SUPPORTED FINDINGS\nNo final model report was available.\n\n"
            "### SOURCES\n- No sources retrieved.\n"
        ),
    )

    validation = validate_report(state)

    assert validation.ok


def test_tool_shaped_report_content_is_flagged() -> None:
    state = RunState(
        run_id="r",
        question="q",
        model="m",
        started_at=datetime.now(UTC),
        evidence=[_evidence()],
        final_report='{"name": "search_technical", "arguments": {"query": "q"}}',
    )

    validation = validate_report(state)

    assert not validation.ok
    assert any("tool call" in problem for problem in validation.problems)


def test_report_includes_required_sections_source_urls_and_jsonl_provenance(
    tmp_path,
) -> None:
    """Would catch reports that cannot be traced to retained evidence."""
    state = RunState(
        run_id="run-1",
        question="What is tested?",
        model="hermes3:8b",
        started_at=datetime.now(UTC),
        final_report="### SOURCE-SUPPORTED FINDINGS\nA fact.",
        evidence=[
            Evidence(
                evidence_id="source-001",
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
        ],
    )

    paths = write_run_outputs(state, tmp_path, {"max_iterations": 4})

    report = paths.report_path.read_text(encoding="utf-8")
    log = [
        json.loads(line)
        for line in paths.log_path.read_text(encoding="utf-8").splitlines()
    ]
    assert "### UNKNOWNS / UNCERTAINTIES" in report
    assert "https://redirected.example/source" in report
    assert log[-1]["run_id"] == "run-1"
    # Artifact paths are persisted relative to the run directory so records
    # remain meaningful when the outputs tree moves between machines.
    assert log[-1]["report_file"] == "report.md"
    assert log[-1]["events_file"] == "events.jsonl"
    assert log[-1]["status"] == "completed"
    evidence_text = tmp_path / "run-1" / "evidence" / "source-001.txt"
    evidence_metadata = tmp_path / "run-1" / "evidence" / "source-001.json"
    assert evidence_text.read_text(encoding="utf-8") == "normalized evidence"
    metadata = json.loads(evidence_metadata.read_text(encoding="utf-8"))
    assert metadata["evidence_id"] == "source-001"
    assert metadata["original_url"] == "https://example.com/source"
    assert metadata["final_url"] == "https://redirected.example/source"
    assert metadata["provider"] == "openalex"
    assert metadata["content_type"] == "text/html"
    assert metadata["text_file"] == "evidence/source-001.txt"
    assert metadata["character_length"] == 19
    assert metadata["utf8_byte_length"] == 19
    assert metadata["content_sha256"] == (
        "891ed395783c65282b5f51c66fe9d55ec8e5f890aef5b4537712d165b0958713"
    )
    assert metadata["retrieved_at"]
    assert sha256(evidence_text.read_bytes()).hexdigest() == metadata["content_sha256"]


def test_write_run_outputs_links_retrieval_events_to_persisted_evidence(
    tmp_path,
) -> None:
    """Would catch a replay artifact that cannot be joined to its provenance event."""
    state = RunState(
        run_id="run-linked",
        question="q",
        model="hermes3:8b",
        started_at=datetime.now(UTC),
        evidence=[
            Evidence(
                evidence_id="source-001",
                original_url="https://example.com/source",
                source_url="https://example.com/final",
                provider="openalex",
                content="body",
                retrieved_at=datetime.now(UTC),
                content_type="text/plain",
                content_sha256=(
                    "230d8358dc8e8890b4c58deeb62912ee2f20357ae92a5cc861b98e68fe31acb5"
                ),
            )
        ],
        events=[
            {
                "event": "source_retrieved",
                "evidence_id": "source-001",
                "evidence_path": "evidence/source-001.txt",
                "content_sha256": (
                    "230d8358dc8e8890b4c58deeb62912ee2f20357ae92a5cc861b98e68fe31acb5"
                ),
            }
        ],
    )

    paths = write_run_outputs(state, tmp_path, {})

    logged_event = json.loads(
        paths.log_path.read_text(encoding="utf-8").splitlines()[0]
    )
    assert logged_event["evidence_id"] == "source-001"
    assert logged_event["evidence_path"] == "evidence/source-001.txt"


def test_write_run_outputs_persists_distinct_evidence_files(tmp_path) -> None:
    """Would catch later retrieved sources overwriting an earlier replay body."""
    timestamp = datetime.now(UTC)
    state = RunState(
        run_id="run-multiple",
        question="q",
        model="hermes3:8b",
        started_at=timestamp,
        evidence=[
            Evidence(
                "source-001",
                "https://one",
                "https://one",
                "openalex",
                "one",
                timestamp,
                "text/plain",
                "7692c3ad3540bb803c020b3aee66cd8887123234ea0c6e7143c0add73ff431ed",
            ),
            Evidence(
                "source-002",
                "https://two",
                "https://two",
                "github",
                "two",
                timestamp,
                "text/plain",
                "3fc4ccfe745870e2c0d99f71f30ff0656c8dedd41cc1d7d3d376b0dbe685e2f3",
            ),
        ],
    )

    write_run_outputs(state, tmp_path, {})

    assert (
        tmp_path / "run-multiple" / "evidence" / "source-001.txt"
    ).read_text() == "one"
    assert (
        tmp_path / "run-multiple" / "evidence" / "source-002.txt"
    ).read_text() == "two"


def test_jsonl_serializes_path_values_in_run_configuration(tmp_path) -> None:
    """Would catch CLI configuration with a Path failing after a completed run."""
    state = RunState("run-2", "q", "hermes3:8b", datetime.now(UTC))

    paths = write_run_outputs(state, tmp_path, {"output_dir": Path("outputs")})

    event = json.loads(paths.log_path.read_text(encoding="utf-8").splitlines()[-1])
    assert event["config"] == {"output_dir": "outputs"}


def test_render_report_keeps_a_fallback_sources_section_singleton() -> None:
    """Would catch fallback reports gaining a second SOURCES section during rendering."""
    state = RunState(
        run_id="run-3",
        question="q",
        model="hermes3:8b",
        started_at=datetime.now(UTC),
        final_report="### SOURCE-SUPPORTED FINDINGS\nNo final model report was available.\n\n### SOURCES\n- No sources retrieved.",
    )

    report = render_report(state)

    assert report.count("### SOURCES") == 1
