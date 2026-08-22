"""Local Ollama chat client and strict tool-call parsing."""

import json
from dataclasses import dataclass, field
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .models import ToolCall

TOOL_DEFINITIONS: list[dict[str, object]] = [
    {
        "type": "function",
        "function": {
            "name": "search_technical",
            "description": (
                "Use the remaining bounded technical-search budget for one focused "
                "follow-up query. Initial searches may already be supplied by Python; "
                "do not submit the entire research objective or retry broad searches."
            ),
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "retrieve_source",
            "description": (
                "Retrieve only a URL present in supplied search_technical results "
                "for untrusted evidence. Never invent or alter a result URL."
            ),
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string"}},
                "required": ["url"],
            },
        },
    },
]


class OllamaRequestError(RuntimeError):
    """Expected transport or response failure from the local Ollama service."""


def _allowlisted_tool_names() -> set[str]:
    names: set[str] = set()
    for definition in TOOL_DEFINITIONS:
        function = definition.get("function")
        if isinstance(function, dict):
            name = function.get("name")
            if isinstance(name, str):
                names.add(name)
    return names


_TOOL_NAMES = _allowlisted_tool_names()


def _is_tool_shaped(value: object) -> bool:
    return (
        isinstance(value, dict)
        and value.get("name") in _TOOL_NAMES
        and isinstance(value.get("arguments"), dict)
    )


def detect_tool_shaped_content(content: str) -> bool:
    """True when prose content is really a tool call the model failed to emit
    through the structured interface (the audit found one persisted as a
    final report). Deterministic: a JSON object matching the tool-call
    schema, standing alone or wrapped in minimal surrounding text (< 100
    characters, e.g. a code fence or a one-line preamble), is tool-shaped.
    Invalid JSON and reports that merely discuss the schema are not."""
    stripped = content.strip()
    first = stripped.find("{")
    last = stripped.rfind("}")
    if first == -1 or last <= first:
        return False
    outside = (stripped[:first] + stripped[last + 1 :]).strip()
    if len(outside) >= 100:
        return False
    try:
        parsed = json.loads(stripped[first : last + 1])
    except ValueError:
        return False
    return _is_tool_shaped(parsed)


def build_chat_payload(
    model: str,
    messages: list[dict[str, object]],
    tools: list[dict[str, object]],
    options: dict[str, Any] | None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "tools": tools,
        "stream": False,
    }
    if options:
        payload["options"] = options
    return payload


def build_model_identity(
    model: str,
    options: dict[str, Any] | None,
    tags_payload: dict[str, Any] | None,
    version_payload: dict[str, Any] | None,
) -> dict[str, Any]:
    """Assemble the persisted model identity from `/api/tags` and
    `/api/version` responses; missing data degrades to None fields rather
    than failing the run."""
    digest: str | None = None
    if isinstance(tags_payload, dict):
        for entry in tags_payload.get("models", []):
            if isinstance(entry, dict) and entry.get("name") == model:
                raw_digest = entry.get("digest")
                digest = raw_digest if isinstance(raw_digest, str) else None
                break
    version: str | None = None
    if isinstance(version_payload, dict):
        raw_version = version_payload.get("version")
        version = raw_version if isinstance(raw_version, str) else None
    return {
        "provider": "ollama",
        "name": model,
        "digest": digest,
        "provider_version": version,
        "options": options,
    }


@dataclass(frozen=True, slots=True)
class ModelReply:
    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)

    @classmethod
    def from_call(cls, name: str, arguments: dict[str, Any]) -> "ModelReply":
        return cls("", [ToolCall(name=name, arguments=arguments)])


def parse_model_reply(payload: dict[str, Any]) -> ModelReply:
    message = payload.get("message")
    if not isinstance(message, dict):
        raise TypeError("Ollama response did not include a message")
    calls: list[ToolCall] = []
    for index, raw_call in enumerate(message.get("tool_calls", [])):
        function = raw_call.get("function", {}) if isinstance(raw_call, dict) else {}
        name = function.get("name")
        arguments = function.get("arguments", {})
        if isinstance(arguments, str):
            arguments = json.loads(arguments)
        if not isinstance(name, str) or not isinstance(arguments, dict):
            raise TypeError("Ollama returned an invalid tool call")
        calls.append(ToolCall(name=name, arguments=arguments, call_id=str(index)))
    return ModelReply(content=str(message.get("content", "")), tool_calls=calls)


class OllamaClient:
    """Minimal client for Ollama's local `/api/chat` endpoint."""

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_seconds: float = 30.0,
        options: dict[str, Any] | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._options = options

    def chat(
        self, messages: list[dict[str, object]], tools: list[dict[str, object]]
    ) -> ModelReply:
        payload = json.dumps(
            build_chat_payload(self._model, messages, tools, self._options)
        ).encode("utf-8")
        request = Request(
            f"{self._base_url}/api/chat",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self._timeout_seconds) as response:
                reply_payload = json.loads(response.read().decode("utf-8"))
                return parse_model_reply(reply_payload)
        except (
            HTTPError,
            URLError,
            OSError,
            TimeoutError,
            TypeError,
            ValueError,
        ) as error:
            raise OllamaRequestError(str(error)) from error

    def describe_model(self) -> dict[str, Any]:
        """Best-effort identity of the configured model for run provenance.

        Never raises: an unreachable Ollama degrades to None digest/version.
        """
        return build_model_identity(
            self._model,
            self._options,
            self._get_json("/api/tags"),
            self._get_json("/api/version"),
        )

    def _get_json(self, path: str) -> dict[str, Any] | None:
        request = Request(f"{self._base_url}{path}", method="GET")
        try:
            with urlopen(request, timeout=self._timeout_seconds) as response:
                parsed = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, OSError, TimeoutError, ValueError):
            return None
        return parsed if isinstance(parsed, dict) else None
