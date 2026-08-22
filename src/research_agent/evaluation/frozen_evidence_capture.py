"""Create one model-independent frozen evidence specimen for later evaluation."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from research_agent.models import Evidence, RetrievalResult, RunState, SearchResult
from research_agent.reporting import write_run_outputs
from research_agent.retrieval import SafeRetriever
from research_agent.search import OpenAlexSearch

OPENALEX_QUERY = "causal real time musical onset detection"
TARGET_TITLE = "Real-time detection of musical onsets with linear prediction and sinusoidal modeling"
EVIDENCE_ID = "source-001"


class Search(Protocol):
    def search(self, query: str, limit: int) -> list[SearchResult]: ...


class Retriever(Protocol):
    def retrieve(self, url: str) -> RetrievalResult: ...


class TargetResultNotFoundError(RuntimeError):
    """The prescribed real OpenAlex result was absent from this one search."""


class RetrievalFailedError(RuntimeError):
    """Safe retrieval did not produce a persistable evidence body."""


@dataclass(frozen=True, slots=True)
class FrozenEvidenceCapture:
    query: str
    provider: str
    title: str
    original_url: str
    final_url: str
    content_type: str
    evidence_path: Path
    manifest_path: Path
    content_sha256: str
    utf8_byte_count: int
    character_count: int
    retrieved_at: datetime


def capture_frozen_evidence(
    output_dir: Path,
    *,
    search: Search | None = None,
    retriever: Retriever | None = None,
    now: Callable[[], datetime] | None = None,
    run_id: str | None = None,
) -> FrozenEvidenceCapture:
    """Capture the sole prescribed OpenAlex work without involving a model."""
    selected = _select_target((search or OpenAlexSearch()).search(OPENALEX_QUERY, 5))
    retrieval = (retriever or SafeRetriever()).retrieve(selected.url)
    if retrieval.error is not None:
        raise RetrievalFailedError(retrieval.error)

    retrieved_at = (now or _utc_now)()
    content_bytes = retrieval.content.encode("utf-8")
    content_sha256 = sha256(content_bytes).hexdigest()
    evidence = Evidence(
        evidence_id=EVIDENCE_ID,
        original_url=selected.url,
        source_url=retrieval.url,
        provider=selected.provider,
        content=retrieval.content,
        retrieved_at=retrieved_at,
        content_type=retrieval.content_type,
        content_sha256=content_sha256,
    )
    capture_run_id = run_id or f"frozen-evidence-{uuid4().hex}"
    state = RunState(
        run_id=capture_run_id,
        question=OPENALEX_QUERY,
        model="evaluation-only/no-model",
        started_at=retrieved_at,
        iterations=0,
        tool_calls=0,
        search_queries=1,
        search_results=[selected],
        evidence=[evidence],
        events=[
            {
                "event": "frozen_evidence_captured",
                "query": OPENALEX_QUERY,
                "provider": selected.provider,
                "title": selected.title,
                "original_url": selected.url,
                "final_url": retrieval.url,
                "evidence_id": EVIDENCE_ID,
                "evidence_path": f"evidence/{EVIDENCE_ID}.txt",
                "content_sha256": content_sha256,
            }
        ],
        final_report="Frozen evidence specimen created without model participation.",
    )
    paths = write_run_outputs(
        state,
        output_dir,
        {
            "evaluation_only": True,
            "provider": selected.provider,
            "query": OPENALEX_QUERY,
        },
    )
    evidence_path = paths.report_path.parent / "evidence" / f"{EVIDENCE_ID}.txt"
    if sha256(evidence_path.read_bytes()).hexdigest() != content_sha256:
        raise RuntimeError("persisted evidence hash verification failed")
    manifest_path = paths.report_path.parent / "capture.json"
    manifest_path.write_text(
        json.dumps(
            {
                "query": OPENALEX_QUERY,
                "provider": selected.provider,
                "title": selected.title,
                "original_url": selected.url,
                "final_url": retrieval.url,
                "content_type": retrieval.content_type,
                "evidence_path": f"evidence/{EVIDENCE_ID}.txt",
                "content_sha256": content_sha256,
                "utf8_byte_count": len(content_bytes),
                "character_count": len(retrieval.content),
                "retrieved_at": retrieved_at.isoformat(),
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    return FrozenEvidenceCapture(
        query=OPENALEX_QUERY,
        provider=selected.provider,
        title=selected.title,
        original_url=selected.url,
        final_url=retrieval.url,
        content_type=retrieval.content_type,
        evidence_path=evidence_path,
        manifest_path=manifest_path,
        content_sha256=content_sha256,
        utf8_byte_count=len(content_bytes),
        character_count=len(retrieval.content),
        retrieved_at=retrieved_at,
    )


def _select_target(results: list[SearchResult]) -> SearchResult:
    for result in results:
        if result.title == TARGET_TITLE and result.provider == "openalex":
            return result
    raise TargetResultNotFoundError(
        f"required target result was not returned by OpenAlex: {TARGET_TITLE}"
    )


def _utc_now() -> datetime:
    return datetime.now(UTC)
