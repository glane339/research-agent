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
    # Explicit generation options sent with every chat request and persisted
    # with the run. Deterministic defaults are for reproducibility/provenance;
    # they do not make generation bit-identical across model/provider builds.
    temperature: float = 0.0
    seed: int = 0
    model_timeout_seconds: float = 60.0

    def generation_options(self) -> dict[str, float | int]:
        return {"temperature": self.temperature, "seed": self.seed}
