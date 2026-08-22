import pytest

from research_agent.models import SearchResult
from research_agent.search import (
    BingHtmlSearch,
    DuckDuckGoHtmlSearch,
    GitHubRepositorySearch,
    OpenAlexSearch,
    SearchProviderError,
    TechnicalSearch,
)


def test_search_normalizes_duckduckgo_redirects_and_deduplicates_results() -> None:
    html = """
    <a class="result__a" href="/l/?uddg=https%3A%2F%2Fexample.com%2Fpaper">Paper</a>
    <a class="result__a" href="https://example.com/paper">Duplicate</a>
    <a class="result__a" href="https://example.org/guide">Guide</a>
    """
    provider = DuckDuckGoHtmlSearch(fetch_html=lambda _: html)

    results = provider.search("onset detection", limit=2)

    assert [(result.title, result.url) for result in results] == [
        ("Paper", "https://example.com/paper"),
        ("Guide", "https://example.org/guide"),
    ]


def test_bing_search_parses_results_and_normalizes_bing_redirect_urls() -> None:
    """Would catch a default adapter that returns redirect URLs or no source URLs."""
    html = """
    <ol id="b_results">
      <li class="b_algo"><h2><a href="https://example.com/direct">Direct result</a></h2></li>
      <li class="b_algo"><h2><a href="https://www.bing.com/ck/a?u=a1aHR0cHM6Ly9leGFtcGxlLm9yZy9wYXBlcg">Paper result</a></h2></li>
    </ol>
    """

    results = BingHtmlSearch(fetch_html=lambda _: html).search(
        "onset detection", limit=5
    )

    assert [(result.title, result.url) for result in results] == [
        ("Direct result", "https://example.com/direct"),
        ("Paper result", "https://example.org/paper"),
    ]


def test_bing_search_rejects_block_or_unrecognized_pages_instead_of_empty_success() -> (
    None
):
    """Would catch provider blocks being misrepresented as legitimate zero results."""
    provider = BingHtmlSearch(
        fetch_html=lambda _: (
            '<form action="/challenge"><p>verify you are human</p></form>'
        )
    )

    with pytest.raises(SearchProviderError, match="blocked or challenged"):
        provider.search("onset detection", limit=5)


def test_bing_search_allows_a_marked_no_results_page() -> None:
    """Would catch legitimate provider zero-result responses being reported as failures."""
    html = '<ol id="b_results"><li class="b_no">There are no results for this query.</li></ol>'

    assert (
        BingHtmlSearch(fetch_html=lambda _: html).search("unlikely query", limit=5)
        == []
    )


def test_duckduckgo_anomaly_page_is_an_explicit_provider_failure() -> None:
    """Would catch DuckDuckGo bot challenges being silently treated as zero results."""
    provider = DuckDuckGoHtmlSearch(
        fetch_html=lambda _: '<form action="//duckduckgo.com/anomaly.js"></form>'
    )

    with pytest.raises(SearchProviderError, match="blocked or challenged"):
        provider.search("onset detection", limit=5)


def test_openalex_search_normalizes_open_access_destinations_and_provenance() -> None:
    """Would catch scholarly results losing their source URL or provider identity."""
    provider = OpenAlexSearch(
        fetch_json=lambda _: {
            "results": [
                {
                    "display_name": "Real-time musical onset detection",
                    "best_oa_location": {
                        "landing_page_url": "https://arxiv.org/abs/1605.07008"
                    },
                    "publication_year": 2016,
                    "abstract_inverted_index": {
                        "An": [0],
                        "onset": [1],
                        "detector": [2],
                    },
                }
            ]
        }
    )

    results = provider.search("musical onset detection", limit=5)

    assert [(item.title, item.url, item.provider) for item in results] == [
        (
            "Real-time musical onset detection",
            "https://arxiv.org/abs/1605.07008",
            "openalex",
        )
    ]
    assert "An onset detector" in results[0].snippet


def test_openalex_search_returns_empty_for_a_legitimate_zero_result_response() -> None:
    """Would catch an empty scholarly result set being misreported as a provider failure."""
    assert OpenAlexSearch(fetch_json=lambda _: {"results": []}).search("none", 5) == []


@pytest.mark.parametrize("payload", [{}, {"results": "invalid"}])
def test_openalex_search_rejects_malformed_provider_responses(
    payload: dict[str, object],
) -> None:
    """Would catch malformed API data being silently represented as an empty search."""
    provider = OpenAlexSearch(fetch_json=lambda _: payload)

    with pytest.raises(SearchProviderError, match="OpenAlex returned malformed"):
        provider.search("onsets", 5)


def test_github_repository_search_normalizes_repository_results_and_provenance() -> (
    None
):
    """Would catch repository search losing its stable public URL or provider identity."""
    provider = GitHubRepositorySearch(
        fetch_json=lambda _: {
            "items": [
                {
                    "full_name": "example/onset-detector",
                    "html_url": "https://github.com/example/onset-detector",
                    "description": "Causal onset detection for audio.",
                }
            ]
        }
    )

    results = provider.search("onset detection", limit=5)

    assert [
        (item.title, item.url, item.snippet, item.provider) for item in results
    ] == [
        (
            "example/onset-detector",
            "https://github.com/example/onset-detector",
            "Causal onset detection for audio.",
            "github",
        )
    ]


def test_github_repository_search_allows_zero_results_but_rejects_rate_limits() -> None:
    """Would catch a rate-limited GitHub response being mistaken for no repositories."""
    assert (
        GitHubRepositorySearch(fetch_json=lambda _: {"items": []}).search("none", 5)
        == []
    )

    provider = GitHubRepositorySearch(
        fetch_json=lambda _: {"message": "API rate limit exceeded"}
    )
    with pytest.raises(SearchProviderError, match="GitHub rate limit"):
        provider.search("onsets", 5)


def test_technical_search_uses_each_provider_with_fixed_result_budgets() -> None:
    """Would catch a composite search exceeding its provider-call or result budget."""
    openalex = RecordingProvider("openalex")
    github = RecordingProvider("github")
    provider = TechnicalSearch([openalex, github])

    results = provider.search("focused onset query", limit=3)

    assert openalex.calls == [("focused onset query", 2)]
    assert github.calls == [("focused onset query", 2)]
    assert len(results) == 3
    assert {item.provider for item in results} == {"openalex", "github"}


def test_technical_search_retains_partial_provider_failures_for_provenance() -> None:
    """Would catch a failed provider being silently represented as a legitimate empty result set."""
    provider = TechnicalSearch([RecordingProvider("openalex"), FailingProvider()])

    results = provider.search("focused onset query", limit=4)

    assert results
    assert provider.last_failures == [("github", "GitHub rate limit exceeded")]


class RecordingProvider:
    def __init__(self, name: str) -> None:
        self.name = name
        self.calls: list[tuple[str, int]] = []

    def search(self, query: str, limit: int):
        self.calls.append((query, limit))
        return [
            SearchResult(
                title=f"{self.name}-{index}",
                url=f"https://example.com/{self.name}/{index}",
                provider=self.name,
            )
            for index in range(limit)
        ]


class FailingProvider:
    provider_name = "github"

    def search(self, query: str, limit: int):
        raise SearchProviderError("GitHub rate limit exceeded")
