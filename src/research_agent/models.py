"""Typed records shared across the research workflow."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class ToolCall:
    name: str
    arguments: dict[str, Any]
    call_id: str = ""


@dataclass(frozen=True, slots=True)
class SearchResult:
    title: str
    url: str
    snippet: str = ""
    provider: str = "unknown"


@dataclass(frozen=True, slots=True)
class RetrievalResult:
    url: str
    content: str = ""
    content_type: str = ""
    error: str | None = None


@dataclass(frozen=True, slots=True)
class Evidence:
    evidence_id: str
    original_url: str
    source_url: str
    provider: str
    content: str
    retrieved_at: datetime
    content_type: str
    content_sha256: str


@dataclass(slots=True)
class RunState:
    run_id: str
    question: str
    model: str
    started_at: datetime
    iterations: int = 0
    tool_calls: int = 0
    search_queries: int = 0
    search_results: list[SearchResult] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    final_report: str = ""
    finished_at: datetime | None = None
