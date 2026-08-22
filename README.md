# Local Research Agent v0.1

This is a small, local technical-research workflow. Deterministic Python first
turns a broad objective into two distinct focused queries. It then uses the
locally running Ollama model `hermes3:8b` to interpret results and select two
allowlisted tools: bounded technical search and safe public-page retrieval.
Python, not the model, enforces all limits.

## Setup

Install development tools and the package:

```powershell
uv sync --group dev
```

Ensure Ollama is running at `http://localhost:11434` and `hermes3:8b` is
installed. The runtime has no package-installation capability.

## Run

```powershell
uv run research-agent "What are the trade-offs of approach X?"
```

Optional limit:

```powershell
uv run research-agent "question" --max-iterations 3
```

Each run writes `outputs/<run-id>/` containing `run.json` (run metadata and
provenance: status, timings, configured limits, generation options, model
digest when available, repository SHA, system-prompt hash), `events.jsonl`
(appended and flushed as events happen, so an interrupted run keeps its
history), `report.md`, and `evidence/`. Retrieved evidence is written the
moment it is captured. Finished runs are also appended to
`outputs/runs-index.jsonl`, an append-only ledger with content hashes —
tamper evidence against accidental rewriting, not a cryptographic guarantee.

A run whose report cites sources that were never retrieved, has no
supporting evidence, or consists of a malformed tool call is recorded with
status `degraded` (the specific problems appear in `run.json` under
`report_validation`) instead of passing as a clean success. A run
interrupted mid-flight stays identifiable: its `run.json` status remains
`running`.

## Safety boundaries and limitations

Only `search_technical` and `retrieve_source` are exposed. A dependency-free,
deterministic Python planner removes generic question framing and creates up to
two ordered, deduplicated queries of at most six words using only words from the
objective. Python executes those queries before the model's first response and
counts them against the existing three-query and eight-tool-call ceilings,
leaving one query slot for a focused model-requested follow-up. Broader model
queries remain rejected before reaching a provider.

Each technical query is sent through the same allowlisted OpenAlex scholarly API
and GitHub repository API path with fixed result budgets; two initial queries
therefore produce at most two requests per provider. Returned result records
retain their provider provenance. Retrieval accepts only URLs returned by that
search boundary, permits only HTTP(S), validates the initial and redirected hosts
against local/private/link-local destinations, limits bytes and content types,
and labels all webpage text as untrusted evidence. The model is instructed to
synthesize supplied evidence, retrieve only result URLs, and never invent URLs.
There is no shell, arbitrary local-file, package-installation,
repository-modification, or arbitrary URL-fetch tool.

OpenAlex and GitHub are public services, not availability guarantees. OpenAlex
may rank broad natural-language questions poorly, GitHub's unauthenticated
search rate budget is limited, and source pages can still reject retrieval or
require JavaScript. This v0.1 does not eliminate every SSRF or prompt-injection
technique: DNS/network conditions can change after validation, and model
synthesis still requires human review. Never treat a report as a benchmark or a
security guarantee.
