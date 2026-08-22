from research_agent.config import ResearchConfig


def test_default_config_has_conservative_research_limits() -> None:
    """Would catch an unsafe increase or loss of the Hermes default."""
    config = ResearchConfig()

    assert config.model == "hermes3:8b"
    assert config.max_iterations == 4
    assert config.max_tool_calls == 8
    assert config.max_planned_queries == 2
    assert config.max_search_queries == 3
    assert config.max_search_results == 5
    assert config.max_retrieval_bytes == 250_000


def test_default_generation_options_are_conservative_and_deterministic() -> None:
    """Would catch model invocation silently relying on provider defaults."""
    config = ResearchConfig()

    assert config.temperature == 0.0
    assert config.seed == 0
    assert config.model_timeout_seconds > 0
    assert config.generation_options() == {"temperature": 0.0, "seed": 0}
