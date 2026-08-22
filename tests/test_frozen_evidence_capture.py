import json
from datetime import UTC, datetime
from hashlib import sha256

import pytest

from research_agent.models import RetrievalResult, SearchResult

TARGET_TITLE = "Real-time detection of musical onsets with linear prediction and sinusoidal modeling"


def test_capture_persists_only_the_exact_openalex_selected_specimen(tmp_path) -> None:
    """Would catch a capture that invents a URL or changes retrieval bytes."""
    from research_agent.evaluation.frozen_evidence_capture import (
        capture_frozen_evidence,
    )

    original_url = "https://example.org/openalex-selected-paper"
    content = "Exact normalized evidence: caf\u00e9\n"
    timestamp = datetime(2026, 8, 21, 23, 30, tzinfo=UTC)

    search = RecordingSearch(
        [
            SearchResult("Unrelated result", "https://example.org/other"),
            SearchResult(TARGET_TITLE, original_url, provider="openalex"),
        ]
    )
    retriever = RecordingRetriever(
        RetrievalResult(
            url="https://example.org/final-paper",
            content=content,
            content_type="text/html",
        )
    )
    capture = capture_frozen_evidence(
        tmp_path,
        search=search,
        retriever=retriever,
        now=lambda: timestamp,
        run_id="frozen-specimen",
    )

    assert capture.query == "causal real time musical onset detection"
    assert capture.title == TARGET_TITLE
    assert capture.original_url == original_url
    assert capture.final_url == "https://example.org/final-paper"
    assert capture.provider == "openalex"
    assert capture.evidence_path == (
        tmp_path / "frozen-specimen" / "evidence" / "source-001.txt"
    )
    assert capture.evidence_path.read_bytes() == content.encode("utf-8")
    assert capture.content_sha256 == (
        "864f845d01f489a7bc71634d8a69207e93dee8b05df520277b4e3647a0151684"
    )
    assert (
        sha256(capture.evidence_path.read_bytes()).hexdigest() == capture.content_sha256
    )
    assert capture.utf8_byte_count == len(content.encode("utf-8"))
    assert capture.character_count == len(content)
    assert search.last_query == ("causal real time musical onset detection", 5)
    assert retriever.last_url == original_url
    manifest = json.loads(capture.manifest_path.read_text(encoding="utf-8"))
    assert manifest["original_url"] == original_url
    assert manifest["evidence_path"] == "evidence/source-001.txt"
    assert manifest["content_sha256"] == capture.content_sha256


def test_capture_stops_when_the_target_is_absent_from_openalex_results(
    tmp_path,
) -> None:
    """Would catch scope expansion beyond the single prescribed OpenAlex search."""
    from research_agent.evaluation.frozen_evidence_capture import (
        TargetResultNotFoundError,
        capture_frozen_evidence,
    )

    search = RecordingSearch([SearchResult("Different paper", "https://example.org/x")])
    retriever = RecordingRetriever(RetrievalResult(url="https://example.org/x"))

    with pytest.raises(TargetResultNotFoundError, match="not returned by OpenAlex"):
        capture_frozen_evidence(tmp_path, search=search, retriever=retriever)

    assert retriever.last_url is None
    assert not list(tmp_path.iterdir())


class RecordingSearch:
    def __init__(self, results: list[SearchResult]) -> None:
        self._results = results
        self.last_query: tuple[str, int] | None = None

    def search(self, query: str, limit: int) -> list[SearchResult]:
        self.last_query = (query, limit)
        return self._results[:limit]


class RecordingRetriever:
    def __init__(self, result: RetrievalResult) -> None:
        self._result = result
        self.last_url: str | None = None

    def retrieve(self, url: str) -> RetrievalResult:
        self.last_url = url
        return self._result
