# Claude Code environment — setup record

Bootstrap performed 2026-08-21 on this Windows machine, for the
`research-agent` repo (`feat/research-agent-v0.1`; no remote was configured
at bootstrap time — an `origin` remote exists now, so the "no remote"
preconditions in the deferred-candidate tables below are stale).
Claude Code 2.1.239 (npm global install), already current for the `latest`
channel at the time of setup. See the final handoff message in the session
transcript for the full validation/security summary; this file is the
durable install-decision record.

## Installed now

### Plugin: `superpowers@claude-plugins-official`

- **Source:** `obra/superpowers`, MIT, installed via the already-registered
  official marketplace (`claude-plugins-official`).
- **Version:** 6.3.0, scope: user (applies to every project on this machine).
- **Purpose:** core dev-methodology skill library — brainstorming, writing
  plans, TDD, systematic debugging, code review (both directions), git
  worktrees, finishing a branch, subagent-driven development, plus
  `dispatching-parallel-agents`, `executing-plans`, `using-superpowers`,
  `writing-skills`.
- **Why selected:** this repo's own prior planning artifacts
  (`docs/superpowers/plans/2026-08-21-research-agent-v0.1.md`) already
  explicitly require `superpowers:executing-plans` — the plan was written
  assuming this plugin. 275k+ GitHub stars, active (last push 2 days before
  install), MIT license. Only hook is `SessionStart`, with a dedicated
  Windows `.cmd` wrapper — no PreToolUse/PostToolUse interception.
- **Configuration location:** `~/.claude/settings.json` /
  `~/.claude.json` (`enabledPlugins`) — user scope, not checked into this repo.
- **Security considerations:** no MCP servers, no arbitrary code execution
  beyond the one narrow session-start hook. Full skill bodies load only
  on invocation (progressive disclosure); ~688 tokens always-on per
  `claude plugin details`.
- **Verification:** `claude plugin list` shows it enabled;
  `claude plugin details superpowers@claude-plugins-official` confirms the
  14-skill inventory and token projection above.

### Project CLAUDE.md, `.claude/rules/`, hooks, skills, agent, permissions

All checked-in project-scope config — see "Claude configuration" in the
final handoff for the full file list. Not third-party; written for this
repo specifically. Full content is in each file; not duplicated here.

## Evaluated but deferred

| Candidate | Capability | Reason deferred | Requirement to revisit |
|---|---|---|---|
| GitHub official MCP (`github/github-mcp-server`) | PRs, issues, Actions, code search | No git remote configured yet, no `gh` CLI installed | **USER ACTION REQUIRED:** add a remote, install `gh` or set up a PAT, then prefer the hosted OAuth endpoint over the local binary |
| Firecrawl MCP | JS-rendered page scrape/crawl/search | Claude Code's native WebSearch/WebFetch already cover current needs; this repo's own design deliberately uses only stdlib HTTP with no JS-rendering requirement | Revisit only if a specific doc source needs JS rendering that WebFetch can't get |
| Perplexity official MCP | Search + Sonar reasoning | Paid API key required, redundant with native WebSearch for now | **USER ACTION REQUIRED:** `PERPLEXITY_API_KEY` if wanted later |
| `openags/paper-search-mcp` (or similar scholarly aggregator) | arXiv/PubMed/bioRxiv/Semantic Scholar/Crossref/OpenAlex search for *Claude Code's own* literature research (not the agent's runtime) | Plausible fit, no credential blocker, but adoption/maintenance/license not independently verified this pass | Do a dedicated diligence pass (stars, last commit, read the actual request code) before installing |
| `Cor-Incorporated/claude-code-skills` | Individual skill patterns | Could not confirm current maintenance activity in this pass | Inspect directly before considering |

## Rejected

| Candidate | Reason |
|---|---|
| MCP reference servers — Filesystem, Git, Fetch, Memory, Time (`modelcontextprotocol/servers`) | Documented by their own maintainers as reference/example implementations, not production-hardened; each duplicates a Claude Code native capability (file edit, git-via-Bash, WebFetch, auto-memory, date context) with no added benefit and, for Filesystem/Git/Memory, a second less-audited write path |
| `K-Dense-AI/scientific-agent-skills` | Active and well-adopted, but wrong domain fit — 163 skills focused on biology/chemistry/genomics/drug discovery, versus this repo's general technical-research CLI. Installing it would be exactly the "giant everything pack" the bootstrap goal explicitly warned against, for near-zero relevant coverage |
| Third-party bash/`jq` git-guardrail hook examples (git-safe, branch-guard, mattpocock/skills git-guardrails) | Unix/bash-only, not Windows-portable as-is; wrote equivalent Python hooks instead (portable to this machine and to Codex/Cursor contexts) |

## MCP matrix

| MCP | Capability | Source | Auth needed | Cost | Write capability | Security risk | Decision |
|---|---|---|---|---|---|---|---|
| GitHub official | PRs, issues, Actions, code search | github/github-mcp-server | PAT or OAuth | Free | Yes (PR/issue creation) | Medium | DEFER — no remote/auth yet |
| Firecrawl | Scrape/search/crawl, JS pages | firecrawl/firecrawl-mcp-server | Keyless tier + paid tiers | Free tier + paid | No | Low-medium | DEFER — no capability gap demonstrated |
| Perplexity official | Search + Sonar | perplexityai/modelcontextprotocol | API key | Pay-per-use | No | Low | DEFER — cost |
| MCP reference: Filesystem | File read/write | modelcontextprotocol/servers | None | Free | Yes | Medium | REJECT — reference-only, duplicates native |
| MCP reference: Git | Git ops | modelcontextprotocol/servers | None | Free | Yes | Medium | REJECT — duplicates native git-via-Bash |
| MCP reference: Fetch | Web fetch | modelcontextprotocol/servers | None | Free | No | Low | REJECT — duplicates native WebFetch |
| MCP reference: Memory | Local knowledge graph | modelcontextprotocol/servers | None | Free | Yes (local) | Low | REJECT — fragments against built-in auto-memory |
| MCP reference: Time | Current time/timezone | modelcontextprotocol/servers | None | Free | No | Trivial | REJECT — redundant |
| Scholarly aggregator (e.g. paper-search-mcp) | arXiv/PubMed/Crossref/OpenAlex/Semantic Scholar search for Claude Code's own use | community | None for most sources | Free | No | Low-medium (unaudited) | DEFER pending diligence |

## Skill/plugin matrix

| Component | Purpose | Overlap | Portability | Maintenance | Decision |
|---|---|---|---|---|---|
| `superpowers` plugin (14 skills) | Dev methodology (TDD, plans, debugging, review, worktrees) | None with project-specific skills below | Claude Code plugin format; not directly loadable by Codex/Cursor, but the *conventions* (dated plan/spec files) are tool-agnostic and already in use in this repo | Very active (275k★, pushed 2 days before install) | INSTALL — done |
| `research-investigation` (project skill) | Structured technical investigation with evidence/hypothesis separation | None — no upstream skill covers this project's evidence-provenance model | Written as plain Agent Skills Markdown; portable in principle to any tool that reads `SKILL.md`-style files, Claude-only in practice today | New, project-authored | Created |
| `implementation-handoff` (project skill) | Produces a self-contained Codex-ready prompt | None | Directly useful for the Claude→Codex handoff this project's workflow depends on | New, project-authored | Created |
| `material-audit` (project skill) | Severity-ranked defect audit with explicit PASS | Distinct from Superpowers' `receiving-code-review`/`requesting-code-review` (those are collaboration workflow; this is the audit content bar) | Portable pattern | New, project-authored | Created |
| `research-evidence-review` (project skill) | Evidence/provenance quality check for research-agent output | None | Project-specific to this repo's evidence model | New, project-authored | Created |
| `reviewer` (project subagent) | Independent post-implementation review | Complements Superpowers' `receiving-code-review` skill rather than duplicating it (that's a collaboration pattern; this is a standing subagent) | Claude Code subagent format only | New, project-authored | Created |
