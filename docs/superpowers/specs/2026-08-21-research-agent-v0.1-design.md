# Research Agent v0.1 Design

> **Historical document.** This is the original design as written on
> 2026-08-21. The shipped v0.1 differs in two ways: the search tool is named
> `search_technical` (not `search_web`), and the live default providers are
> OpenAlex + GitHub repository search — DuckDuckGo HTML search exists in
> `search.py` but is not wired in. `README.md` and
> `.claude/rules/research-integrity.md` describe the current behavior.

## Goal

Provide a safe, local command-line technical-research workflow using `hermes3:8b` through Ollama: plan, search, retrieve public evidence, reason within hard limits, and write a source-backed Markdown report with JSONL provenance.

## Boundaries

The controller exposes exactly two typed capabilities: `search_web` and `retrieve_source`. Hermes never receives shell, filesystem, repository, or arbitrary-network tools. The controller validates and executes each request, tracks every action, and terminates at configured iteration, tool-call, search-result, and response-size limits.

Retrieved text is wrapped as untrusted evidence. It is data only and cannot alter prompts, capabilities, or controller limits. URL validation occurs before a request and on every redirect destination; HTTP(S) destinations resolving to loopback, private, link-local, multicast, reserved, or unspecified addresses are rejected.

## Components

- `config.py`: immutable limits and output location configuration.
- `models.py`: typed tool calls, sources, evidence, and run records.
- `ollama.py`: HTTP client for local Ollama and tool-call parsing.
- `search.py`: replaceable `SearchProvider` protocol and DuckDuckGo HTML implementation.
- `retrieval.py`: safe bounded HTTP page retrieval and text extraction.
- `controller.py`: the bounded research loop and tool dispatch.
- `reporting.py`: Markdown report and JSONL event persistence.
- `cli.py`: minimal command-line entry point.

## Dependencies

Runtime uses only the Python standard library. Development dependencies are `pytest`, `ruff`, and `basedpyright` for deterministic test, style, and type validation.

## Failure Behavior

Tool, model, search, and retrieval failures become logged events and untrusted/error context for Hermes where useful. Limit exhaustion ends the loop and asks for the best evidence-bounded report. A final controller-generated fallback report is written if Ollama fails before returning one.

## Known Limits

DuckDuckGo HTML can rate-limit or alter markup. DNS rebinding and all SSRF variants cannot be fully eliminated by a small portable client; the implementation validates URL hosts and each actual connection target as far as stdlib HTTP redirect handling permits. Search snippets and HTML extraction can omit relevant context.
