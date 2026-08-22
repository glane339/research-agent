"""Configuration for bounded research runs."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ResearchConfig:
    """Limits enforced by the controller, independently of model behavior."""

    model: str = "hermes3:8b"
    ollama_url: str = "http://localhost:11434"
    max_iterations: int = 4
    max_tool_calls: int = 8
    max_planned_queries: int = 2
    max_search_queries: int = 3
    max_search_query_words: int = 6
    max_search_results: int = 5
    max_retrieval_bytes: int = 250_000
    request_timeout_seconds: float = 15.0
    output_dir: Path = Path("outputs")
