"""Bounded retrieval of public web pages."""

import ipaddress
import socket
from collections.abc import Callable
from email.message import Message
from html.parser import HTMLParser
from http.client import HTTPMessage
from typing import IO, Protocol, Self
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .models import RetrievalResult


class UrlSafetyError(ValueError):
    """Raised when a URL could reach a local or non-public destination."""


Resolver = Callable[[str], list[str]]


def _resolve_host(host: str) -> list[str]:
    addresses = {record[4][0] for record in socket.getaddrinfo(host, None)}
    return sorted(address for address in addresses if isinstance(address, str))


def validate_public_url(url: str, resolver: Resolver = _resolve_host) -> None:
    parsed = urlparse(url)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        raise UrlSafetyError("unsafe URL")
    try:
        addresses = resolver(parsed.hostname)
    except OSError as error:
        raise UrlSafetyError("unsafe URL") from error
    if not addresses:
        raise UrlSafetyError("unsafe URL")
    for address in addresses:
        try:
            if not ipaddress.ip_address(address).is_global:
                raise UrlSafetyError("unsafe URL")
        except ValueError as error:
            raise UrlSafetyError("unsafe URL") from error


class _SafeRedirectHandler(HTTPRedirectHandler):
    def __init__(self, resolver: Resolver) -> None:
        super().__init__()
        self._resolver = resolver

    def redirect_request(
        self,
        req: Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> Request | None:
        validate_public_url(newurl, self._resolver)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _Response(Protocol):
    headers: Message

    def read(self, size: int = -1) -> bytes: ...

    def geturl(self) -> str: ...

    def __enter__(self) -> Self: ...

    def __exit__(self, *args: object) -> None: ...


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def text(self) -> str:
        return " ".join(" ".join(self.parts).split())


class SafeRetriever:
    """Retrieves only bounded textual public resources."""

    def __init__(
        self,
        max_bytes: int = 250_000,
        timeout_seconds: float = 15.0,
        resolver: Resolver = _resolve_host,
        opener: Callable[[Request], _Response] | None = None,
    ) -> None:
        self._max_bytes = max_bytes
        self._timeout_seconds = timeout_seconds
        self._resolver = resolver
        self._opener = opener

    def retrieve(self, url: str) -> RetrievalResult:
        try:
            validate_public_url(url, self._resolver)
            request = Request(url, headers={"User-Agent": "research-agent/0.1"})
            response = self._open(request)
            with response:
                final_url = response.geturl()
                validate_public_url(final_url, self._resolver)
                content_type = (
                    str(response.headers.get("Content-Type", ""))
                    .split(";", 1)[0]
                    .lower()
                )
                if content_type not in {"text/html", "text/plain"}:
                    return RetrievalResult(
                        url=final_url, error="unsupported content type"
                    )
                body = response.read(self._max_bytes + 1)
                if len(body) > self._max_bytes:
                    return RetrievalResult(
                        url=final_url, error="response exceeds maximum size"
                    )
        except UrlSafetyError:
            return RetrievalResult(url=url, error="unsafe URL")
        except (HTTPError, URLError, OSError, TimeoutError) as error:
            return RetrievalResult(url=url, error=f"retrieval failed: {error}")

        decoded = body.decode("utf-8", errors="replace")
        if content_type == "text/html":
            parser = _TextExtractor()
            parser.feed(decoded)
            decoded = parser.text()
        return RetrievalResult(
            url=final_url, content=decoded, content_type=content_type
        )

    def _open(self, request: Request) -> _Response:
        if self._opener is not None:
            return self._opener(request)
        opener = build_opener(_SafeRedirectHandler(self._resolver))
        return opener.open(request, timeout=self._timeout_seconds)
