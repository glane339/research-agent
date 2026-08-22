import re

import pytest

from research_agent.query_planner import plan_queries


@pytest.mark.parametrize(
    "objective",
    [
        (
            "What open-source approaches exist for causal real-time musical onset "
            "detection, and which appear worth experimentally evaluating for a "
            "Python application targeting very low decision latency?"
        ),
        (
            "How can a Python service reduce PostgreSQL connection pool contention "
            "under burst traffic?"
        ),
        (
            "Which statistical methods are robust for estimating heart rate "
            "variability from noisy wearable sensor data?"
        ),
    ],
)
def test_broad_objectives_produce_distinct_focused_queries(objective: str) -> None:
    """Would catch planning that emits only one broad query or near-duplicate truncations."""
    queries = plan_queries(objective, max_queries=2, max_words=6)
    objective_words = set(re.findall(r"[a-z0-9]+", objective.lower()))

    assert len(queries) == 2
    assert all(len(query.split()) <= 6 for query in queries)
    assert all(set(query.split()) <= objective_words for query in queries)
    assert len(set(queries[0].split()) ^ set(queries[1].split())) >= 2
    assert all(len(query.split()) < len(objective.split()) for query in queries)


def test_query_planning_is_deterministic_deduplicated_and_bounded() -> None:
    """Would catch unstable ordering, duplicate variants, or query-count overflow."""
    objective = (
        "How should distributed tracing, tracing, and service telemetry be used "
        "to diagnose intermittent request latency?"
    )

    first = plan_queries(objective, max_queries=4, max_words=5)
    second = plan_queries(objective, max_queries=4, max_words=5)

    assert first == second
    assert len(first) <= 4
    assert len(first) == len(set(first))
    assert all(0 < len(query.split()) <= 5 for query in first)


def test_query_count_respects_a_smaller_configured_maximum() -> None:
    """Would catch the planner ignoring a stricter caller-supplied query budget."""
    queries = plan_queries(
        "What techniques improve deterministic message processing under load?",
        max_queries=1,
        max_words=6,
    )

    assert len(queries) == 1


def test_question_framing_and_punctuation_do_not_pollute_queries() -> None:
    """Would catch question scaffolding surviving as low-value search terms."""
    queries = plan_queries(
        "What, if anything, should we investigate about lock-free queue fairness?",
        max_queries=2,
        max_words=6,
    )

    assert queries
    assert not (
        {"what", "if", "anything", "should", "we"} & set(" ".join(queries).split())
    )
    assert all(re.fullmatch(r"[a-z0-9]+(?: [a-z0-9]+)*", query) for query in queries)
