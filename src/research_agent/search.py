"""Replaceable web-search adapters."""

import base64
import binascii
import json
from collections.abc import Callable, Sequence
from html.parser import HTMLParser
from math import ceil
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote_plus, unquote, urlencode, urlparse
from urllib.request import Request, urlopen

from .models import SearchResult


class SearchProvider(Protocol):
    def search(self, query: str, limit: int) -> list[SearchResult]: ...


class SearchProviderError(RuntimeError):
    """Expected transport or decoding failure from a web-search provider."""


JsonFetcher = Callable[[str], dict[str, object]]


def _fetch_json(url: str, headers: dict[str, str]) -> dict[str, object]:
    request = Request(url, headers=headers)
    try:
        with urlopen(request, timeout=15) as response:
            payload: Any = json.loads(response.read(1_000_000).decode("utf-8"))
    except (
        HTTPError,
        URLError,
        OSError,
        TimeoutError,
        UnicodeDecodeError,
        json.JSONDecodeError,
    ) as error:
        raise SearchProviderError(str(error)) from error
    if not isinstance(payload, dict):
        raise SearchProviderError("provider returned a malformed JSON response")
    return payload


class OpenAlexSearch:
    """OpenAlex public-API adapter for focused scholarly technical searches."""

    provider_name = "openalex"

    def __init__(self, fetch_json: JsonFetcher | None = None) -> None:
        self._fetch_json = fetch_json or self._default_fetch_json

    def search(self, query: str, limit: int) -> list[SearchResult]:
        if limit < 1:
            return []
        payload = self._fetch_json(query)
        raw_results = payload.get("results")
        if not isinstance(raw_results, list):
            raise SearchProviderError("OpenAlex returned malformed results")
        results: list[SearchResult] = []
        for raw_result in raw_results:
            if not isinstance(raw_result, dict):
                continue
            title = raw_result.get("display_name")
            url = self._result_url(raw_result)
            if isinstance(title, str) and url is not None:
                results.append(
                    SearchResult(
                        title=title,
                        url=url,
                        snippet=self._snippet(raw_result),
                        provider=self.provider_name,
                    )
                )
            if len(results) >= limit:
                break
        return results

    @staticmethod
    def _result_url(result: dict[str, object]) -> str | None:
        for location_key in ("best_oa_location", "primary_location"):
            location = result.get(location_key)
            if isinstance(location, dict):
                url = location.get("landing_page_url")
                if isinstance(url, str) and urlparse(url).scheme in {"http", "https"}:
                    return url
        doi = result.get("doi")
        return (
            doi
            if isinstance(doi, str) and urlparse(doi).scheme in {"http", "https"}
            else None
        )

    @staticmethod
    def _snippet(result: dict[str, object]) -> str:
        index = result.get("abstract_inverted_index")
        if isinstance(index, dict):
            positions: list[tuple[int, str]] = []
            for word, indexes in index.items():
                if isinstance(word, str) and isinstance(indexes, list):
                    positions.extend(
                        (position, word)
                        for position in indexes
                        if isinstance(position, int)
                    )
            if positions:
                return " ".join(word for _, word in sorted(positions))[:500]
        year = result.get("publication_year")
        return (
            f"OpenAlex scholarly work ({year})"
            if isinstance(year, int)
            else "OpenAlex scholarly work"
        )

    @staticmethod
    def _default_fetch_json(query: str) -> dict[str, object]:
        return _fetch_json(
            f"https://api.openalex.org/works?{urlencode({'search': query, 'per-page': 5})}",
            {"User-Agent": "research-agent/0.1 (local technical research)"},
        )


class GitHubRepositorySearch:
    """GitHub public repository-search adapter for focused implementation queries."""

    provider_name = "github"

    def __init__(self, fetch_json: JsonFetcher | None = None) -> None:
        self._fetch_json = fetch_json or self._default_fetch_json

    def search(self, query: str, limit: int) -> list[SearchResult]:
        if limit < 1:
            return []
        payload = self._fetch_json(query)
        message = payload.get("message")
        if isinstance(message, str) and "rate limit" in message.lower():
            raise SearchProviderError("GitHub rate limit exceeded")
        raw_items = payload.get("items")
        if not isinstance(raw_items, list):
            raise SearchProviderError("GitHub returned malformed results")
        results: list[SearchResult] = []
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            name = item.get("full_name")
            url = item.get("html_url")
            description = item.get("description")
            if (
                isinstance(name, str)
                and isinstance(url, str)
                and urlparse(url).scheme in {"http", "https"}
            ):
                results.append(
                    SearchResult(
                        title=name,
                        url=url,
                        snippet=description if isinstance(description, str) else "",
                        provider=self.provider_name,
                    )
                )
            if len(results) >= limit:
                break
        return results

    @staticmethod
    def _default_fetch_json(query: str) -> dict[str, object]:
        return _fetch_json(
            f"https://api.github.com/search/repositories?{urlencode({'q': query, 'per_page': 5})}",
            {
                "Accept": "application/vnd.github+json",
                "User-Agent": "research-agent/0.1",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )


class TechnicalSearch:
    """Small bounded composition of allowlisted technical-source providers."""

    def __init__(self, providers: Sequence[SearchProvider]) -> None:
        self._providers = tuple(providers)
        self.last_failures: list[tuple[str, str]] = []

    def search(self, query: str, limit: int) -> list[SearchResult]:
        self.last_failures = []
        if limit < 1 or not self._providers:
            return []
        provider_limit = ceil(limit / len(self._providers))
        results: list[SearchResult] = []
        errors: list[SearchProviderError] = []
        for provider in self._providers:
            try:
                results.extend(provider.search(query, provider_limit))
            except SearchProviderError as error:
                errors.append(error)
                provider_name = getattr(
                    provider, "provider_name", type(provider).__name__
                )
                self.last_failures.append((str(provider_name), str(error)))
        if not results and errors:
            raise errors[0]
        return results[:limit]


class _DuckDuckGoResultParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.results: list[tuple[str, str]] = []
        self._href: str | None = None
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "a" and "result__a" in (attributes.get("class") or ""):
            self._href = attributes.get("href")
            self._parts = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            self.results.append(("".join(self._parts).strip(), self._href))
            self._href = None
            self._parts = []


def _normalize_result_url(href: str) -> str | None:
    parsed = urlparse(href)
    if parsed.path == "/l/":
        values = parse_qs(parsed.query).get("uddg", [])
        return unquote(values[0]) if values else None
    return href if parsed.scheme in {"http", "https"} else None


class DuckDuckGoHtmlSearch:
    """DuckDuckGo HTML adapter; its markup is contained within this module."""

    def __init__(self, fetch_html: Callable[[str], str] | None = None) -> None:
        self._fetch_html = fetch_html or self._default_fetch_html

    def search(self, query: str, limit: int) -> list[SearchResult]:
        html = self._fetch_html(query)
        if "anomaly.js" in html.lower():
            raise SearchProviderError("DuckDuckGo blocked or challenged this request")
        parser = _DuckDuckGoResultParser()
        parser.feed(html)
        results: list[SearchResult] = []
        seen: set[str] = set()
        for title, href in parser.results:
            url = _normalize_result_url(href)
            if url is not None and url not in seen:
                results.append(SearchResult(title=title, url=url))
                seen.add(url)
            if len(results) >= limit:
                break
        return results

    @staticmethod
    def _default_fetch_html(query: str) -> str:
        url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
        request = Request(url, headers={"User-Agent": "research-agent/0.1"})
        try:
            with urlopen(request, timeout=15) as response:
                return response.read(1_000_000).decode("utf-8", errors="replace")
        except (HTTPError, URLError, OSError, TimeoutError) as error:
            raise SearchProviderError(str(error)) from error


class _BingResultParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.results: list[tuple[str, str]] = []
        self._result_depth = 0
        self._in_heading = False
        self._href: str | None = None
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "li" and "b_algo" in (attributes.get("class") or ""):
            self._result_depth += 1
        elif self._result_depth and tag == "h2":
            self._in_heading = True
        elif self._result_depth and self._in_heading and tag == "a":
            self._href = attributes.get("href")
            self._parts = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            self.results.append(("".join(self._parts).strip(), self._href))
            self._href = None
            self._parts = []
        elif tag == "h2":
            self._in_heading = False
        elif tag == "li" and self._result_depth:
            self._result_depth -= 1


def _normalize_bing_result_url(href: str) -> str | None:
    parsed = urlparse(href)
    if parsed.scheme not in {"http", "https"}:
        return None
    if parsed.hostname and parsed.hostname.lower().endswith("bing.com"):
        encoded = parse_qs(parsed.query).get("u", [])
        if encoded and encoded[0].startswith("a1"):
            try:
                decoded = base64.urlsafe_b64decode(encoded[0][2:] + "===").decode(
                    "utf-8"
                )
            except (UnicodeDecodeError, binascii.Error):
                return None
            decoded_url = urlparse(decoded)
            if decoded_url.scheme in {"http", "https"}:
                return decoded
    return href


class BingHtmlSearch:
    """Bing HTML adapter used by v0.1's default search boundary."""

    def __init__(self, fetch_html: Callable[[str], str] | None = None) -> None:
        self._fetch_html = fetch_html or self._default_fetch_html

    def search(self, query: str, limit: int) -> list[SearchResult]:
        html = self._fetch_html(query)
        lowered = html.lower()
        if any(
            marker in lowered
            for marker in ("captcha", "verify you are human", "/challenge")
        ):
            raise SearchProviderError("Bing blocked or challenged this request")
        parser = _BingResultParser()
        parser.feed(html)
        results: list[SearchResult] = []
        seen: set[str] = set()
        for title, href in parser.results:
            url = _normalize_bing_result_url(href)
            if url is not None and url not in seen:
                results.append(SearchResult(title=title, url=url))
                seen.add(url)
            if len(results) >= limit:
                break
        if results or "b_no" in lowered or "there are no results" in lowered:
            return results
        raise SearchProviderError("Bing returned no recognizable search results")

    @staticmethod
    def _default_fetch_html(query: str) -> str:
        url = f"https://www.bing.com/search?q={quote_plus(query)}"
        request = Request(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 Chrome/120 Safari/537.36"
                ),
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        try:
            with urlopen(request, timeout=15) as response:
                return response.read(1_000_000).decode("utf-8", errors="replace")
        except (HTTPError, URLError, OSError, TimeoutError) as error:
            raise SearchProviderError(str(error)) from error
