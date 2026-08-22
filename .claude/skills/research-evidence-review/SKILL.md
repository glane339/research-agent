---
name: research-evidence-review
description: Use when reviewing a research-agent run's output (report.md/events.jsonl) or any research findings for evidence quality — source authenticity, provenance, query fidelity, and whether generated interpretation is being passed off as retrieved evidence.
---

# Research evidence review

Checks the *evidence integrity* of a research output, not its writing
quality. Applies to this repo's own run outputs (`outputs/<run-id>/`) and to
findings produced by the `research-investigation` skill.

## Checks

1. **Source authenticity.** Does every cited source actually exist at the
   given URL/reference, and does it say what it's cited as saying? Don't
   trust a plausible-sounding citation without checking it.

2. **Provenance.** Can each piece of evidence be traced to where it came
   from (provider, URL, query that surfaced it)? For this repo's runs,
   provenance should be intact in `events.jsonl` — a report claim with no
   traceable source in the JSONL is a defect, not a style nit.

3. **Query fidelity.** Did the actual search queries match the stated
   research question, or did they silently drift/broaden? For this repo,
   check against `query_planner.py`'s bounds (max queries, max words) —
   Hermes should never have gotten more query budget than
   `ResearchConfig` allows.

4. **Evidence completeness.** Are there claims in the report with no
   supporting evidence at all — i.e., the model asserting something rather
   than synthesizing retrieved content?

5. **Retrieved evidence vs. generated interpretation.** This is the core
   check: is untrusted retrieved text clearly distinguished from the model's
   own reasoning/synthesis, both in the report's structure and in how you
   describe it back to the user? Never characterize the model's inference as
   "the evidence shows."

## Output

List each evidence-integrity issue found (with the specific claim/source
involved), then an explicit verdict: evidence-sound, or not — don't leave it
implicit. This is a quality check on the evidence chain, not a benchmark or
a correctness guarantee for the underlying research question.
