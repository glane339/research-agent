"""Deterministic, bounded decomposition of technical research objectives."""

import re

_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
_CLAUSE_PATTERN = re.compile(r"[,;:?.!]+|\b(?:and|but|whereas|while|which)\b")

# Generic question scaffolding and research-task wording, not domain vocabulary.
_FILLER_WORDS = frozenset(
    {
        "a",
        "about",
        "an",
        "anything",
        "appear",
        "approach",
        "approaches",
        "are",
        "be",
        "been",
        "being",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "evaluate",
        "evaluating",
        "evaluation",
        "exist",
        "experimentally",
        "for",
        "from",
        "has",
        "have",
        "how",
        "if",
        "in",
        "investigate",
        "is",
        "it",
        "methods",
        "of",
        "on",
        "or",
        "our",
        "reduce",
        "research",
        "should",
        "that",
        "the",
        "their",
        "there",
        "these",
        "this",
        "to",
        "under",
        "used",
        "very",
        "we",
        "what",
        "when",
        "where",
        "who",
        "why",
        "with",
        "worth",
        "would",
    }
)


def plan_queries(objective: str, *, max_queries: int, max_words: int) -> list[str]:
    """Return ordered, distinct focused queries made only from objective words."""
    if max_queries < 1 or max_words < 1:
        return []

    clauses = [
        words
        for part in _CLAUSE_PATTERN.split(objective.lower())
        if (words := _meaningful_words(part))
    ]
    all_words = [word for clause in clauses for word in clause]
    if len(all_words) < 3:
        return []

    primary = max(clauses, key=len)
    candidates = [primary[-max_words:]]
    secondary = [word for clause in clauses if clause is not primary for word in clause]
    if secondary and max_words > 1:
        anchor_size = min(len(primary), max(2, max_words // 2))
        candidates.append(
            [*primary[-anchor_size:], *_spread(secondary, max_words - anchor_size)]
        )
    candidates.extend((all_words[:max_words], all_words[-max_words:]))

    queries: list[str] = []
    token_sets: list[set[str]] = []
    for words in candidates:
        query = " ".join(words[:max_words])
        tokens = set(words[:max_words])
        if not query or query in queries:
            continue
        if token_sets and all(len(tokens ^ existing) < 2 for existing in token_sets):
            continue
        queries.append(query)
        token_sets.append(tokens)
        if len(queries) >= max_queries:
            break
    return queries


def _meaningful_words(text: str) -> list[str]:
    return [word for word in _TOKEN_PATTERN.findall(text) if word not in _FILLER_WORDS]


def _spread(words: list[str], limit: int) -> list[str]:
    """Keep both the start and tail of a constraint clause within its allowance."""
    if limit < 1:
        return []
    if len(words) <= limit:
        return words
    if limit == 1:
        return words[-1:]
    return [words[0], *words[-(limit - 1) :]]
