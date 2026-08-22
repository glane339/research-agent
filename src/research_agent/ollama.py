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
        self, base_url: str, model: str, timeout_seconds: float = 30.0
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout_seconds = timeout_seconds

    def chat(
        self, messages: list[dict[str, object]], tools: list[dict[str, object]]
    ) -> ModelReply:
        payload = json.dumps(
            {
                "model": self._model,
                "messages": messages,
                "tools": tools,
                "stream": False,
            }
        ).encode("utf-8")
        request = Request(
            f"{self._base_url}/api/chat",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self._timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
                return parse_model_reply(payload)
        except (
            HTTPError,
            URLError,
            OSError,
            TimeoutError,
            TypeError,
            ValueError,
        ) as error:
            raise OllamaRequestError(str(error)) from error
