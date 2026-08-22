---
name: material-audit
description: Use when auditing a change, PR, or piece of code for material defects rather than style. Reports only findings that matter, each with severity/location/evidence/consequence/smallest fix, and returns an explicit PASS when there's nothing material.
---

# Material audit

An audit that returns "looks fine" with no findings and no explicit verdict
is indistinguishable from an audit that wasn't done carefully. This skill
forces a real verdict.

## What counts as material

A defect that would cause wrong output, a crash, a security regression (see
`.claude/rules/research-integrity.md` for this project's specific security
boundary), silent data loss, or a violation of an explicit project rule
(scope creep, a widened allowlist, a weakened safety check). Style
preferences, hypothetical future-proofing, and "could also do X" suggestions
are not material — don't report them here.

## For each material finding, report

- **Severity** — would this actually bite someone, and how badly.
- **Location** — file:line.
- **Evidence** — the specific code/behavior that's wrong, quoted or cited
  precisely enough that someone can verify it without re-deriving it.
- **Consequence** — concretely, what breaks and under what condition
  (specific input/state → wrong output/crash), not a vague "could cause
  issues."
- **Smallest corrective action** — the minimal fix, not a redesign.

## Verdict

If no material defect survives this bar, say so explicitly: **PASS**. Don't
pad a clean audit with minor style notes to look thorough — that defeats the
purpose of a signal the reader can trust.

## Before auditing research-agent runtime code

Read `.claude/rules/research-integrity.md` first. A change that weakens the
SSRF check, widens the allowlisted providers/tools, or lets retrieved
content influence control flow is always material, regardless of how small
the diff looks.
