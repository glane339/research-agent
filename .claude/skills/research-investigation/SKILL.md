---
name: research-investigation
description: Use when investigating a technical/research question for this project (architecture options, prior art, library choices, approach comparisons) before proposing a change. Separates repo evidence from external evidence, records provenance, and ends in findings — never modifies production code.
---

# Research investigation

A disciplined way to answer "what's the right approach for X" without either
guessing or silently mixing what you observed with what you inferred.

## Steps

1. **State the question precisely.** Write the actual question being
   answered, not the vague prompt that triggered it. If it's ambiguous, say
   what you're choosing to answer and why.

2. **Separate repo evidence from external evidence, explicitly.**
   - Repo evidence: what you found by reading this codebase (cite file:line).
   - External evidence: what you found via search/fetch/docs (cite the
     source URL or repo).
   Never let one silently stand in for the other in your findings.

3. **Search authoritative sources first.** Prefer official docs, the
   upstream repo, and primary sources over blog posts and "awesome" lists.
   Note when something is community opinion vs. documented behavior.

4. **Record provenance as you go**, not reconstructed afterward — source,
   date/version where it matters, and whether you actually read it or are
   inferring from a summary.

5. **Distinguish findings from hypotheses.** A finding is something you
   directly observed (in code or a source). A hypothesis is your reasoning
   about what it implies. Label hypotheses as such.

6. **Do not change production code as part of an investigation.** If the
   investigation turns up a defect or an obvious fix, record it as a finding
   for the handoff — don't fix it inline unless explicitly asked to
   implement.

7. **End with actionable findings**, not a narrated research log: what you
   now know, what you're still uncertain about, and — if relevant — a
   recommendation with its main tradeoff. If the next step is implementation,
   consider handing off with the `implementation-handoff` skill rather than
   writing code directly.
