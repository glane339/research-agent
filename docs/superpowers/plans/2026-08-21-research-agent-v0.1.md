# Research Agent v0.1 Implementation Plan

> **Historical document.** Original plan as written on 2026-08-21. The
> shipped v0.1 renamed `search_web` to `search_technical` and wired
> OpenAlex + GitHub as the live default providers instead of DuckDuckGo.
> `README.md` describes current behavior.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a bounded local technical-research CLI using Ollama Hermes, web search, safe source retrieval, provenance, and reports.

**Architecture:** Small typed standard-library modules isolate local model access, replaceable search, safe retrieval, orchestration, and output. Python retains authority over all tool execution and limits.

**Tech Stack:** Python 3.12, uv, standard library runtime, pytest, Ruff, BasedPyright.

**Spec:** `docs/superpowers/specs/2026-08-21-research-agent-v0.1-design.md`

## Global Constraints

- Keep `hermes3:8b` the default runtime model and use local Ollama at `http://localhost:11434`.
- Expose only `search_web` and `retrieve_source` to Hermes; no shell, arbitrary filesystem, repository, or arbitrary network capability.
- Keep DuckDuckGo parsing behind a replaceable search adapter.
- Validate unsafe destinations before requests and every redirect; constrain response size, content type, and timeout.
- Enforce iteration, tool-call, search-result, and retrieval-size limits in Python.
- Keep retrieved webpages explicitly marked as untrusted evidence.
- Do not commit, create a branch, or install dependencies during agent execution.

---

### Task 1: Project configuration and data contracts

**Files:**
- Modify: `pyproject.toml`
- Create: `src/research_agent/config.py`, `src/research_agent/models.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces: `ResearchConfig`, `ToolCall`, `SearchResult`, `Evidence`, and `RunState` dataclasses.

- [ ] **Step 1: Write failing defaults test**

```python
def test_default_config_has_conservative_research_limits() -> None:
    config = ResearchConfig()
    assert config.model == "hermes3:8b"
    assert config.max_iterations == 4
    assert config.max_tool_calls == 8
```

- [ ] **Step 2: Run the test and observe import failure**

Run: `uv run pytest tests/test_config.py -q`

- [ ] **Step 3: Add typed configuration and domain dataclasses**

```python
@dataclass(frozen=True)
class ResearchConfig:
    model: str = "hermes3:8b"
    max_iterations: int = 4
    max_tool_calls: int = 8
```

- [ ] **Step 4: Run the targeted test**

Run: `uv run pytest tests/test_config.py -q`

### Task 2: Safe search and retrieval boundaries

**Files:**
- Create: `src/research_agent/search.py`, `src/research_agent/retrieval.py`
- Test: `tests/test_search.py`, `tests/test_retrieval.py`

**Interfaces:**
- Consumes: `SearchResult`, `ResearchConfig`.
- Produces: `SearchProvider.search(query, limit)` and `SafeRetriever.retrieve(url)`.

- [ ] **Step 1: Write failing unsafe-URL, size, and normalized-result tests**

```python
def test_retriever_rejects_loopback_url() -> None:
    assert SafeRetriever().retrieve("http://127.0.0.1/private").error == "unsafe URL"
```

- [ ] **Step 2: Run targeted boundary tests and observe import failure**

Run: `uv run pytest tests/test_search.py tests/test_retrieval.py -q`

- [ ] **Step 3: Implement a replaceable DuckDuckGo provider and safe retriever**

```python
class SearchProvider(Protocol):
    def search(self, query: str, limit: int) -> list[SearchResult]: ...
```

- [ ] **Step 4: Run targeted boundary tests**

Run: `uv run pytest tests/test_search.py tests/test_retrieval.py -q`

### Task 3: Ollama tool calls and bounded controller

**Files:**
- Create: `src/research_agent/ollama.py`, `src/research_agent/controller.py`
- Test: `tests/test_ollama.py`, `tests/test_controller.py`

**Interfaces:**
- Consumes: model client, `SearchProvider`, `SafeRetriever`, `ResearchConfig`.
- Produces: `ResearchController.run(question) -> RunState`.

- [ ] **Step 1: Write failing tests for parsed calls, limits, and untrusted evidence**

```python
def test_controller_stops_after_maximum_tool_calls() -> None:
    state = ResearchController(
        fake_model, fake_search, fake_retriever, ResearchConfig(max_tool_calls=1)
    ).run("q")
    assert state.tool_calls == 1
```

- [ ] **Step 2: Run controller tests and observe import failure**

Run: `uv run pytest tests/test_ollama.py tests/test_controller.py -q`

- [ ] **Step 3: Implement typed tool definitions, Ollama parsing, and limit-enforced dispatch**

```python
TOOL_DEFINITIONS = [
    {"type": "function", "function": {"name": "search_web"}},
    {"type": "function", "function": {"name": "retrieve_source"}},
]
```

- [ ] **Step 4: Run controller tests**

Run: `uv run pytest tests/test_ollama.py tests/test_controller.py -q`

### Task 4: Persistent outputs and command line

**Files:**
- Create: `src/research_agent/reporting.py`, `src/research_agent/cli.py`
- Modify: `src/research_agent/__init__.py`, `README.md`
- Test: `tests/test_reporting.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: `RunState`.
- Produces: a Markdown report path, JSONL log path, and `research-agent` command.

- [ ] **Step 1: Write failing report/provenance and graceful-failure tests**

```python
def test_report_includes_required_sections_and_recorded_urls(tmp_path: Path) -> None:
    report = write_report(state_with_source, tmp_path)
    assert "### SOURCES" in report.read_text()
```

- [ ] **Step 2: Run output tests and observe import failure**

Run: `uv run pytest tests/test_reporting.py tests/test_cli.py -q`

- [ ] **Step 3: Implement JSONL output, Markdown report, CLI, and setup documentation**

```python
parser.add_argument("question")
parser.add_argument("--max-iterations", type=int)
```

- [ ] **Step 4: Run output tests**

Run: `uv run pytest tests/test_reporting.py tests/test_cli.py -q`

### Task 5: Full validation and controlled live workflow

**Files:**
- Modify: project files only if validation reveals a defect.

- [ ] **Step 1: Run deterministic suite and static checks**

Run: `uv run pytest -q; uv run ruff check .; uv run ruff format --check .; uv run basedpyright`

- [ ] **Step 2: Run the required controlled live command**

Run: `uv run research-agent "What open-source approaches exist for causal real-time musical onset detection, and which appear worth experimentally evaluating for a Python application targeting very low decision latency?"`

- [ ] **Step 3: Inspect generated report and JSONL evidence before reporting results**

Run: `Get-ChildItem outputs -Recurse`
