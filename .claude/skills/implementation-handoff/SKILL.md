---
name: implementation-handoff
description: Use when Claude Code has finished planning or investigating a change that Codex (or another tool) should implement. Produces a single self-contained, Codex-ready prompt so the receiving tool doesn't need this conversation's context.
---

# Implementation handoff

This project's workflow splits work across tools: Claude Code plans and
investigates, Codex does substantial implementation. A handoff prompt has to
stand alone — the implementer has none of this conversation's context.

## Output structure

Produce exactly these sections, in order:

```
GOAL
<one or two sentences: what should exist when this is done, and why>

SCOPE
<the files/modules expected to change; explicitly what's in bounds>

AUTHORITATIVE CONTEXT
<the specific facts the implementer needs and shouldn't have to re-derive:
file:line references, relevant existing interfaces/types, the design doc or
spec section that governs this, any constraint from
.claude/rules/research-integrity.md that applies>

ACCEPTANCE CRITERIA
<concrete, checkable conditions — ideally expressed as tests that should
pass, not prose adjectives like "robust" or "clean">

CONSTRAINTS / NON-GOALS
<what NOT to change, and why — e.g. "don't widen the allowlisted providers",
"don't touch retrieval.py's SSRF checks", "no unrelated refactoring">

REQUIRED VALIDATION
<the exact commands from .claude/rules/testing.md that must be run and pass
before this is considered done>

REQUIRED OUTPUT / HANDOFF
<what the implementer should report back: what changed, validation results,
anything they had to deviate from the plan on and why>
```

## Before writing the handoff

- Confirm the investigation/plan is actually settled — a handoff to Codex is
  an implementation authorization, not a rough idea. If there's a real
  open question, resolve it first or flag it explicitly in the handoff
  rather than letting the implementer guess.
- Pull acceptance criteria from an existing plan file
  (`docs/superpowers/plans/*.md`) if one already covers this work, instead of
  re-deriving them.
- Keep it dense. The implementer reads this once and starts working from it —
  don't pad it with restated background it doesn't need to act.
