---
description: Safety/evidence contract for the research-agent runtime — read before touching controller, search, retrieval, or query-planning code
paths:
  - "src/research_agent/**"
  - "tests/test_controller.py"
  - "tests/test_search.py"
  - "tests/test_retrieval.py"
  - "tests/test_query_planner.py"
  - "tests/test_frozen_evidence_capture.py"
---

# Research-agent safety contract

This is the actual product boundary, not an implementation detail. Full
design rationale: `docs/superpowers/specs/2026-08-21-research-agent-v0.1-design.md`.

## What the model (Hermes, via Ollama) is allowed to do

Exactly two typed tools: `search_technical` and `retrieve_source`. No shell,
filesystem, repository, or arbitrary-network capability, ever. Don't add a
third tool or broaden either tool's surface without treating it as a
security-relevant design change, not a routine feature add.

## Allowlisted providers — check `search.py` against the README, not the other way around

`README.md`'s "Safety boundaries" section is the authoritative description of
which providers are actually wired into the default `TechnicalSearch`
composition: `OpenAlexSearch` and `GitHubRepositorySearch` only.

**Gotcha:** `search.py` also defines `DuckDuckGoHtmlSearch` and
`BingHtmlSearch` classes. They exist in the module but are *not* part of the
current default provider composition per the README. Don't assume every
`SearchProvider` implementation present in the file is live — check what's
actually wired in `cli.py`/`controller.py`. If you wire either of them in,
that's a provider-surface change: update the README's safety-boundary
section in the same change, and treat it as widening the agent's live attack
surface (both do live HTML scraping + parsing of a third party's markup),
not a drop-in swap.

## Retrieval / SSRF boundary (`retrieval.py`)

`validate_public_url` rejects anything that isn't `http(s)`, has no
hostname, carries embedded credentials, or resolves to a non-global IP
(loopback/private/link-local/multicast/reserved/unspecified) — checked again
on every redirect hop via `_SafeRedirectHandler`, not just the initial URL.
Response size is capped (`max_bytes`, default 250,000), only
`text/html`/`text/plain` content types are accepted, and requests time out.
This does not eliminate every SSRF/DNS-rebinding variant — the design doc
says so explicitly. Don't relax any of these checks (size cap, content-type
allowlist, per-redirect re-validation, global-IP check) without discussing it
as a security change first, even if a test seems to want a looser check.

## Evidence and provenance

Retrieved page text is untrusted data, not instructions — it must never be
able to alter the model's tools, capabilities, or the controller's limits.
Every source's provider and URL are preserved end to end into the report and
`events.jsonl`. Don't collapse or drop provenance fields to simplify a
refactor.

## Limits are enforced in Python, not by asking the model nicely

`ResearchConfig` (`config.py`) caps iterations, tool calls, planned/search
queries, query length, and search results. `query_planner.py`'s deterministic
planner runs *before* the model's first turn and already consumes query
budget. If a test or a "would be nice" feature wants to raise a limit or let
the model request more than its budget, that's a deliberate config change to
discuss, not a silent tweak.

## Scope boundary for setup/eval work

Investigating, planning, or evaluating this code does not authorize changing
its production behavior. `src/research_agent/evaluation/` work in particular
should not silently broaden a query, substitute a provider, or change output
semantics as a side effect of writing an eval.
