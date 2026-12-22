# Pillar 1 (v2): Loop-Engineered & Tool-Calling Template Ingestion + AI Evals Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Loop-Engineered (`Act → Observe → Decide → Repeat`), autonomously tool-selecting Agentic Template & Pre-Qualifier Ingestion Engine powered by RunPod `muse-glimmer-1.5-30b` (Vision, 262K context, 300s timeout), complete with an execution-trace `ToolTracker` and a Lecture 17/18 Deterministic + LLM-as-a-Judge Evaluation & Human Scorecard Suite.

**Architecture:** Global Document Scout segments `1..N` framework PDFs into `GlobalFrameworkContext` and `SectionWindow`s. Each section enters a nested `LangGraph` Loop-Engineered Harness: an **Inner ReAct Loop** where `muse-glimmer-1.5-30b` analyses the section and chooses from 7 deterministic perception/vision/math/grounding tools (recorded in `SectionExecutionTrace`), and an **Outer Goal-Verification Loop** (deterministic Python invariants + independent Multimodal Critic) that either approves the contract or feeds structured defect observations back to repeat (`max_outer_rounds = 3`). Stage 3 links cross-section variables, persists to an isolated Sandbox Triple Store, exports Niriksha V2 schemas, and grades quality against a 4-class Golden Dataset into a Human Visual Scorecard HTML.

**Tech Stack:** Python 3.11+, `pydantic>=2.7`, `langgraph`, `pymupdf`, `docling`, `simpleeval`, `httpx`, `tenacity`, `Pillow`, `sqlalchemy[asyncio]`, `aiosqlite`, `qdrant-client` (local disk mode), `fastembed` (`BAAI/bge-base-en-v1.5`), `pytest`, `pytest-asyncio`.

**Spec:** `D:\Jai\Projects\EKAMVISTAR\niriksha_agent_lab\docs\specs\2026-12-21-pillar1-template-ingestion-design.md`

## Global Constraints

- **Approved RunPod Model Envelope:** `LLM_MODEL="muse-glimmer-1.5-30b"`, `RUNPOD_CONTEXT_WINDOW=262144`, `RUNPOD_SAFE_PROMPT_CHARS=90000`, `RUNPOD_DEFAULT_MAX_TOKENS=32768`, `RUNPOD_HARD_CAP_MAX_TOKENS=32768`, `RUNPOD_MAX_CONCURRENT_REQUESTS=3` (`asyncio.Semaphore(3)`), `RUNPOD_TIMEOUT_SECONDS=300` (configurable via `.env`).
- **Database Isolation:** Zero connections to `EkamVistar_Niriksha`'s live PostgreSQL or Qdrant instances; all persistence lives under `D:\Jai\Projects\EKAMVISTAR\niriksha_agent_lab\sandbox_data\`.
- **Zero Framework Hardcoding:** No NBA-specific regexes, YAML profiles, or `booklet_cards.json` overrides inside `src/`.
- **Loop & Math Guardrails:** Inner ReAct loop capped at `max_tool_steps_per_round = 10`; outer Goal-Verification loop capped at `max_outer_rounds = 3`. All arithmetic runs through `simpleeval` AST (zero LLM mental math), and every `EligibilityGateRule` requires a Python-verified verbatim quote.

## Review Focus

1. **RunPod vLLM server without `--enable-auto-tool-choice` rejecting native `tools=[...]` (HTTP 400/422):** `RunPodVisionToolGateway` must transparently fall back from native OpenAI `tools` to Structured ReAct JSON Action Envelope (`{"thought", "action", "tool_name", "tool_args"}`) and normalize both into `AgentStepDecision` (pinned in Task 2).
2. **Division-by-zero in formulas (`AF1 / RF1` when `RF1 == 0`) & line-wrapped PDF quotes (`"auto-\nnomous"`):** `math_sandbox.py` returns a structured `MathEvalError` observation rather than crashing, and `quote_verifier.py` normalizes hyphenated line breaks while rejecting fabricated numbers (pinned in Task 3).
3. **Encrypted/corrupt PDF or invalid/zero-area crop bbox requested by the agent's `view_pdf_region_image` tool:** `PerceptionStore` raises `TemplatePerceptionError` on corrupt/encrypted PDFs and clamps arbitrary agent crop coordinates safely inside `page.rect` with minimum `16x16` pt area (pinned in Task 4).
4. **Infinite / repetitive tool-calling loop (agent calling the exact same tool + args repeatedly):** `ToolWorkbench` + `loop_graph.py` detect duplicate `(tool_name, canonical_args)` calls, return a cached result with a nudge to move forward, and enforce `max_tool_steps_per_round = 10` & `max_outer_rounds = 3`, plus invalidate disk checkpoints when `pdf_sha256` changes (pinned in Task 7).
5. **Flaky or uncalibrated LLM-as-a-Judge accepting a broken deterministic contract:** `evals/runner.py` enforces Lecture 18's strict two-layer rule (`final_pass = deterministic_pass and all_5_judge_scores >= 4`) so a `5/5` prose judge score can never override a failed deterministic column/math/tool-trace check (pinned in Task 10).

---

## Planned File Structure (`D:\Jai\Projects\EKAMVISTAR\niriksha_agent_lab\`)

```text
niriksha_agent_lab/
├── pyproject.toml
├── .env.example
├── .gitignore
├── src/
│   ├── __init__.py
│   ├── config.py                         # SandboxSettings (muse-glimmer-1.5-30b 262K/32K/300s/concurrency=3, loop limits)
│   ├── contracts/
│   │   ├── __init__.py
│   │   ├── common.py                     # ProvenanceSpan, TimeClockSpec, ReferenceKnowledgeBlock, GlobalFrameworkContext
│   │   ├── section.py                    # SemanticEvidenceSpec, TableOrFormBlueprint, MetaTableSpec, VariableAndMathContract, SectionRequirementContract
│   │   ├── eligibility.py                # EligibilityGateRule, EligibilityGateContract, FrameworkBundleContract
│   │   └── traces.py                     # ToolCallRecord, OuterLoopFeedback, LoopRoundRecord, SectionExecutionTrace
│   ├── gateway/
│   │   ├── __init__.py
│   │   └── runpod_client.py              # RunPodVisionToolGateway (vision + native tools[] w/ JSON ReAct fallback + Semaphore(3))
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── math_sandbox.py               # simpleeval AST compiler, clamps/brackets, worked-example runner
│   │   ├── quote_verifier.py             # Line-wrap-safe verbatim quote & numeric anchor verifier
│   │   └── workbench.py                  # 7 agent tools + ToolTracker recording into SectionExecutionTrace
│   ├── perception/
│   │   ├── __init__.py
│   │   └── pdf_cache.py                  # PyMuPDF + Docling table/layout cache & high-DPI PNG region cropper
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── scout.py                      # Agent 1: Global Document Scout & SectionWindow slicer
│   │   ├── section_react_agent.py        # Inner Loop (Act): Autonomous tool-selecting ReAct agent
│   │   ├── critic_harness.py             # Outer Loop (Observe & Decide): Deterministic invariants + Multimodal Critic
│   │   ├── loop_graph.py                 # LangGraph Nested Loop Harness + SHA-256 disk checkpoints
│   │   └── global_linker.py              # Cross-section variable linker (RF vs RDF), marks audit & incremental bundle merger
│   ├── storage/
│   │   ├── __init__.py
│   │   └── triple_store.py               # Isolated Vault JSON + async SQLite + QdrantClient(path=...)
│   ├── adapters/
│   │   ├── __init__.py
│   │   └── niriksha_v2_adapter.py        # Deterministic converter to Niriksha TemplateFieldSchema & PreQualifierRuleSetSchema
│   ├── evals/
│   │   ├── __init__.py
│   │   ├── golden_schema.py              # GoldenEvalCase, DeterministicEvalResult, JudgeRubricScores, CaseEvalReport
│   │   ├── deterministic_checks.py       # Layer 1 code eval (schema, columns, math, quotes, ToolTracker trace assertions)
│   │   ├── llm_judge.py                  # Layer 2 LLM-as-a-Judge (5 rubrics 1–5 w/ hallucination_free + pairwise Old-vs-New)
│   │   ├── runner.py                     # Evaluation orchestrator
│   │   └── html_scorecard.py             # Human-friendly HTML Scorecard + Loop Replay visualizer
│   ├── ui/
│   │   └── gateway_studio.html           # Split-pane Document Gateway Studio UI (PDF BBox viewer + 4-tab inspector + live SSE)
│   ├── api.py                            # FastAPI server powering the Sandbox Document Gateway Studio (http://localhost:8090)
│   └── cli.py                            # CLI: ingest, attach, eval, serve-ui
└── tests/
    ├── fixtures/
    │   ├── make_companion_pq_pdf.py      # Deterministic 2-page Pre-Qualifier companion PDF generator
    │   └── golden_dataset_nba.json       # 4-class Golden Dataset covering Normal, Edge, Out-of-Scope & Adversarial cases
    ├── test_contracts_and_traces.py
    ├── test_runpod_gateway.py
    ├── test_math_and_quotes.py
    ├── test_perception_and_workbench.py
    ├── test_scout.py
    ├── test_loop_engineering_graph.py
    ├── test_global_linker.py
    ├── test_storage_and_adapter.py
    └── test_eval_pipeline.py
```

---

### Task 1: Sandbox Packaging, `muse-glimmer-1.5-30b` Config, Core Contracts & Execution Trace Schemas

**Files:**
- Create: `pyproject.toml`, `.env.example`, `.gitignore`, `src/__init__.py`, `src/config.py`
- Create: `src/contracts/__init__.py`, `src/contracts/common.py`, `src/contracts/section.py`, `src/contracts/eligibility.py`, `src/contracts/traces.py`
- Test: `tests/test_contracts_and_traces.py`

**Interfaces:**
- Consumes: None.
- Produces:
  - `SandboxSettings` & `get_settings()` (`src/config.py` — defaults to `LLM_MODEL="muse-glimmer-1.5-30b"`, `RUNPOD_CONTEXT_WINDOW=262144`, `RUNPOD_SAFE_PROMPT_CHARS=90000`, `RUNPOD_DEFAULT_MAX_TOKENS=32768`, `RUNPOD_MAX_CONCURRENT_REQUESTS=3`, `RUNPOD_TIMEOUT_SECONDS=300`)
  - Domain contracts: `GlobalFrameworkContext`, `SectionRequirementContract`, `SemanticEvidenceSpec`, `TableOrFormBlueprint`, `MetaTableSpec`, `CompiledFormulaSpec`, `WorkedExampleTest`, `VariableAndMathContract`, `EligibilityGateRule`, `EligibilityGateContract`, `FrameworkBundleContract`
  - Trace contracts (`src/contracts/traces.py`): `ToolCallRecord` (`step: int`, `tool_name: str`, `arguments: dict`, `result_summary: str`, `duration_ms: float`, `had_image: bool`), `OuterLoopFeedback` (`round_index: int`, `passed: bool`, `deterministic_errors: list[str]`, `critic_errors: list[str]`, `suggested_next_tools: list[str]`), `SectionExecutionTrace`

- [ ] **Step 1: Write `pyproject.toml`, `.env.example`, `.gitignore`, and failing tests in `tests/test_contracts_and_traces.py`**

```python
from src.config import SandboxSettings
from src.contracts.section import TableOrFormBlueprint
from src.contracts.traces import SectionExecutionTrace, ToolCallRecord


def test_default_settings_match_approved_muse_glimmer_30b_specs():
    cfg = SandboxSettings()
    assert cfg.LLM_MODEL == "muse-glimmer-1.5-30b"
    assert cfg.RUNPOD_CONTEXT_WINDOW == 262144
    assert cfg.RUNPOD_SAFE_PROMPT_CHARS == 90000
    assert cfg.RUNPOD_HARD_CAP_MAX_TOKENS == 32768
    assert cfg.RUNPOD_MAX_CONCURRENT_REQUESTS == 3
    assert cfg.RUNPOD_TIMEOUT_SECONDS == 300


def test_trace_records_tool_sequence_and_merged_header_expansion():
    bp = TableOrFormBlueprint.from_header_grid(
        table_id="A9",
        caption="Table No. A9",
        archetype="repeating_entity_table",
        header_rows=[["S.N.", "Dept", "CAY", "CAY"], ["S.N.", "Dept", "Prof", "Assoc"]],
    )
    assert [c.label for c in bp.leaf_columns] == ["S.N.", "Dept", "CAY - Prof", "CAY - Assoc"]
    trace = SectionExecutionTrace(section_code="A.9")
    trace.record_tool(ToolCallRecord(step=1, tool_name="detect_tables_docling", arguments={"page": 6}, result_summary="1 table", duration_ms=42.0))
    assert trace.tools_used == ["detect_tables_docling"]
```

- [ ] **Step 2: Create `.venv`, install dependencies, and verify test fails**

Run: `python -m venv .venv; .\.venv\Scripts\pip install -e ".[dev]"; .\.venv\Scripts\pytest tests/test_contracts_and_traces.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `src/config.py` and `src/contracts/{common,section,eligibility,traces}.py`**

Include all 5 universal table/form archetypes, `MetaTableSpec`, `TableOrFormBlueprint.from_header_grid(...)`, and `SectionExecutionTrace` helper properties (`tools_used`, `total_tool_calls`, `self_healed: bool`).

- [ ] **Step 4: Run test to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_contracts_and_traces.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add pyproject.toml .env.example .gitignore src/ tests/test_contracts_and_traces.py
git commit -m "feat(contracts): add muse-glimmer-1.5-30b config, Pillar 1 contracts, and execution trace schemas"
```

---

### Task 2: Multimodal & Dual-Mode Tool-Calling `RunPodVisionToolGateway`

**Files:**
- Create: `src/gateway/__init__.py`, `src/gateway/runpod_client.py`
- Test: `tests/test_runpod_gateway.py`

**Interfaces:**
- Consumes: `SandboxSettings` (`src/config.py`)
- Produces:
  - `AgentStepDecision` (`thought: str`, `action: Literal["call_tool", "final_answer"]`, `tool_name: str | None`, `tool_args: dict[str, Any]`, `final_payload: dict[str, Any] | None`, `usage: dict[str, int]`)
  - `class AgentLLMProtocol(Protocol)`:
    - `async def generate_structured(self, *, system_prompt: str, user_prompt: str, response_model: type[T], images_png: list[bytes] | None = None, max_tokens: int = 8192, temperature: float = 0.1) -> T`
    - `async def next_agent_step(self, *, messages: list[dict[str, Any]], tools_schema: list[dict[str, Any]], max_tokens: int = 8192, temperature: float = 0.1) -> AgentStepDecision`
  - `class RunPodVisionToolGateway(AgentLLMProtocol)`

- [ ] **Step 1: Write failing tests in `tests/test_runpod_gateway.py` (including Review Focus #1 native `tools[]` -> JSON ReAct fallback & `90,000`-char prompt guard)**

```python
import httpx
import pytest
from src.config import SandboxSettings
from src.gateway.runpod_client import RunPodVisionToolGateway


@pytest.mark.asyncio
async def test_falls_back_to_json_react_envelope_when_server_rejects_native_tools():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.read().decode()
        calls.append(body)
        if '"tools"' in body:
            return httpx.Response(400, json={"error": "tool choice not enabled on server"})
        return httpx.Response(200, json={
            "choices": [{"message": {"content": '{"thought":"check page 35 fraction","action":"call_tool","tool_name":"view_pdf_region_image","tool_args":{"page_number":35}}'}}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 35},
        })

    gw = RunPodVisionToolGateway(
        settings=SandboxSettings(LLM_BASE_URL="https://mock.local/v1", LLM_API_KEY="rk_test"),
        transport=httpx.MockTransport(handler),
    )
    step = await gw.next_agent_step(
        messages=[{"role": "user", "content": "Extract Section 5.3"}],
        tools_schema=[{"type": "function", "function": {"name": "view_pdf_region_image", "parameters": {"type": "object"}}}],
    )
    assert step.action == "call_tool"
    assert step.tool_name == "view_pdf_region_image"
    assert step.tool_args == {"page_number": 35}
    assert len(calls) == 2
```

- [ ] **Step 2: Run test to verify failure**

Run: `.\.venv\Scripts\pytest tests/test_runpod_gateway.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `src/gateway/runpod_client.py`**

Enforce `asyncio.Semaphore(settings.RUNPOD_MAX_CONCURRENT_REQUESTS)`, `timeout=settings.RUNPOD_TIMEOUT_SECONDS`, `RUNPOD_SAFE_PROMPT_CHARS=90000` safety check, base64 PNG `image_url` multimodal message assembly, and automatic fallback from native OpenAI `tools` (`tool_calls`) to JSON ReAct Action Envelope (`json_schema` -> `json_object`) cached per gateway instance once probed.

- [ ] **Step 4: Run test to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_runpod_gateway.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add src/gateway/ tests/test_runpod_gateway.py
git commit -m "feat(gateway): add RunPodVisionToolGateway for muse-glimmer-1.5-30b with vision and dual-mode tool calling"
```

---

### Task 3: Deterministic `simpleeval` Math Sandbox & Line-Wrap-Safe Quote Verifier

**Files:**
- Create: `src/tools/__init__.py`, `src/tools/math_sandbox.py`, `src/tools/quote_verifier.py`
- Test: `tests/test_math_and_quotes.py`

**Interfaces:**
- Consumes: `CompiledFormulaSpec`, `WorkedExampleTest` (`src/contracts/section.py`)
- Produces:
  - `MathEvalError`
  - `validate_formula_ast(expression: str) -> list[str]`
  - `compile_and_eval_formula(expression: str, variables: dict[str, float | int | bool]) -> float | bool`
  - `run_worked_example(formula: CompiledFormulaSpec, example: WorkedExampleTest) -> WorkedExampleTest`
  - `verify_quote_on_pages(quote: str, page_texts: dict[int, str]) -> tuple[bool, int | None]`

- [ ] **Step 1: Write failing tests in `tests/test_math_and_quotes.py` (NBA Page 35 Cadre fraction, Page 26 floor override, Review Focus #2 zero-division & line-wrapped quote checks)**

```python
import pytest
from src.contracts.section import CompiledFormulaSpec, WorkedExampleTest
from src.tools.math_sandbox import MathEvalError, compile_and_eval_formula, run_worked_example
from src.tools.quote_verifier import verify_quote_on_pages


def test_page35_cadre_fraction_and_zero_division_safety():
    expr = "0 if (AF1 == 0 and AF2 == 0) else min(25.0, ((AF1 / RF1) + ((AF2 / RF2) * 0.6) + ((AF3 / RF3) * 0.4)) * 12.5)"
    spec = CompiledFormulaSpec(target_symbol="cadre_marks", expression=expr)
    res = run_worked_example(
        spec,
        WorkedExampleTest(label="Case 2", inputs={"AF1": 1, "RF1": 1, "AF2": 4, "RF2": 2, "AF3": 8, "RF3": 9}, expected_output=25.0),
    )
    assert res.passed is True and res.computed_output == 25.0
    with pytest.raises(MathEvalError, match="division by zero"):
        compile_and_eval_formula("AF1 / RF1", {"AF1": 1, "RF1": 0})


def test_quote_verifier_normalizes_hyphen_wraps_and_rejects_ungrounded_thresholds():
    pages = {3: "apply for Tier 1 only when fully academically auto-\nnomous."}
    assert verify_quote_on_pages("apply for Tier 1 only when fully academically autonomous", pages) == (True, 3)
    assert verify_quote_on_pages("minimum 20% faculty with Ph.D.", pages) == (False, None)
```

- [ ] **Step 2: Run test to verify failure**

Run: `.\.venv\Scripts\pytest tests/test_math_and_quotes.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `src/tools/math_sandbox.py` and `src/tools/quote_verifier.py`**

Allow arithmetic, boolean logic, ternary `IfExp`, and `min`/`max`/`round`/`abs`/`sum`/`avg` in `simpleeval`; verify both normalized text substring match and exact presence of every numeric literal from `quote` on the matched page.

- [ ] **Step 4: Run test to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_math_and_quotes.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add src/tools/ tests/test_math_and_quotes.py
git commit -m "feat(tools): add simpleeval math sandbox and verbatim quote grounding verifier"
```

---

### Task 4: Hybrid PDF Perception Cache & The 7-Tool Agent Workbench (`ToolTracker`)

**Files:**
- Create: `src/perception/__init__.py`, `src/perception/pdf_cache.py`, `src/tools/workbench.py`
- Test: `tests/test_perception_and_workbench.py`

**Interfaces:**
- Consumes: `math_sandbox.py`, `quote_verifier.py`, `GlobalFrameworkContext`, `SectionExecutionTrace`
- Produces:
  - `TemplatePerceptionError`, `PerceptionStore` (`ingest_pdf`, `get_page`, `render_crop_png`)
  - `ToolExecutionResult` (`text_observation: str`, `image_png: bytes | None = None`, `submitted_payload: dict | None = None`)
  - `class AgentToolWorkbench`:
    - `tools_openai_schema() -> list[dict[str, Any]]` (exposes the 7 tools: `read_page_layout`, `detect_tables_docling`, `view_pdf_region_image`, `test_formula_python`, `verify_verbatim_quote`, `lookup_global_context`, `submit_section_contract`)
    - `execute(tool_name: str, tool_args: dict[str, Any], trace: SectionExecutionTrace) -> ToolExecutionResult`

- [ ] **Step 1: Write failing tests in `tests/test_perception_and_workbench.py` (testing Page 6 & Page 29 unruled tables on real NBA PDF, Review Focus #3 bbox clamping, and Lecture 18 `ToolTracker` trace logging)**

```python
from pathlib import Path
import pytest
from src.contracts.common import GlobalFrameworkContext
from src.contracts.traces import SectionExecutionTrace
from src.perception.pdf_cache import PerceptionStore, TemplatePerceptionError
from src.tools.workbench import AgentToolWorkbench

NBA_PDF = Path(r"D:\Jai\Projects\EKAMVISTAR\niriksha_agent_lab\real_samples\templates\2-SAR-UG-EG-T1_1 August 2024_revised_Format_20240801144723 (2) (1).pdf")


def test_workbench_detects_borderless_nba_tables_clamps_bboxes_and_tracks_traces(tmp_path):
    store = PerceptionStore(cache_dir=tmp_path)
    sha = store.ingest_pdf(str(NBA_PDF), pages=[6, 29, 35])
    wb = AgentToolWorkbench(pdf_sha256=sha, pdf_filename=NBA_PDF.name, store=store, global_context=GlobalFrameworkContext(framework_code="NBA"))
    trace = SectionExecutionTrace(section_code="5.3")

    t_res = wb.execute("detect_tables_docling", {"page_number": 6}, trace)
    assert "A9" in t_res.text_observation or "table" in t_res.text_observation.lower()

    img_res = wb.execute("view_pdf_region_image", {"page_number": 35, "bbox": [100, 100, 100, 100]}, trace)
    assert img_res.image_png is not None and img_res.image_png.startswith(b"\x89PNG")

    m_res = wb.execute("test_formula_python", {"expression": "(1 + 1.2 + 0.36) * 12.5", "inputs": {}, "expected_output": 32.0}, trace)
    assert "PASS" in m_res.text_observation
    assert trace.tools_used == ["detect_tables_docling", "view_pdf_region_image", "test_formula_python"]
```

- [ ] **Step 2: Run test to verify failure**

Run: `.\.venv\Scripts\pytest tests/test_perception_and_workbench.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `src/perception/pdf_cache.py` and `src/tools/workbench.py`**

Cache `PyMuPDF` text/captions + `Docling` table cells on disk by `(pdf_sha256, page_number)` (with caption-region fallback so Page 6 `Table A9` and Page 29 `Table 5A` always surface), clamp invalid/degenerate crop boxes to safe `>= 16x16` pt inside `page.rect`, and record every tool invocation, canonical arguments, timing, and observation summary into `SectionExecutionTrace`.

- [ ] **Step 4: Run test to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_perception_and_workbench.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add src/perception/ src/tools/workbench.py tests/test_perception_and_workbench.py
git commit -m "feat(workbench): add PyMuPDF+Docling perception cache and 7-tool AgentToolWorkbench with ToolTracker"
```

---

### Task 5: Agent 1 — Global Document Scout & Section Window Segmenter

**Files:**
- Create: `src/agents/__init__.py`, `src/agents/scout.py`
- Test: `tests/test_scout.py`

**Interfaces:**
- Consumes: `PerceptionStore`, `AgentLLMProtocol`, `GlobalFrameworkContext`
- Produces:
  - `SectionWindow` (`section_code: str`, `parent_code: str | None`, `title: str`, `node_kind: Literal["FILLABLE_SECTION", "PART_HEADER", "UNIT_HEADER", "REFERENCE_ANNEXURE"]`, `marks: float | None`, `start_page: int`, `end_page: int`, `initial_text: str`, `table_captions_seen: list[str]`, `has_worked_examples: bool`, `is_eligibility_candidate: bool`)
  - `async def run_document_scout(pdf_sha256: str, store: PerceptionStore, llm: AgentLLMProtocol) -> tuple[GlobalFrameworkContext, list[SectionWindow]]`

- [ ] **Step 1: Write failing tests in `tests/test_scout.py`**

```python
from pathlib import Path
from src.agents.scout import build_deterministic_section_windows
from src.perception.pdf_cache import PerceptionStore

NBA_PDF = Path(r"D:\Jai\Projects\EKAMVISTAR\niriksha_agent_lab\real_samples\templates\2-SAR-UG-EG-T1_1 August 2024_revised_Format_20240801144723 (2) (1).pdf")


def test_scout_maps_1000_marks_sections_worked_examples_and_annexures(tmp_path):
    store = PerceptionStore(cache_dir=tmp_path)
    sha = store.ingest_pdf(str(NBA_PDF), pages=[2, 3, 8, 11, 14, 18, 19, 35, 55, 58])
    windows, marks_summary = build_deterministic_section_windows(sha, store)
    by_code = {w.section_code: w for w in windows}
    assert marks_summary["total"] == 1000.0
    assert "1.2.3" in by_code and "Table No.1.3.3.1" in "".join(by_code["1.2.3"].table_captions_seen)
    assert "2.2" in by_code
    assert any(w.node_kind == "REFERENCE_ANNEXURE" for w in windows)
```

- [ ] **Step 2: Run test to verify failure**

Run: `.\.venv\Scripts\pytest tests/test_scout.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `src/agents/scout.py`**

Extract TOC/Summary marks, multi-page section spans, `"Example for Table..."` attachments (kept inside their owning section's window with `has_worked_examples=True` rather than leaked as separate fillable sections), and enrich `GlobalFrameworkContext` (`time_clocks`, `reference_dictionaries`) via `llm.generate_structured`.

- [ ] **Step 4: Run test to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_scout.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add src/agents/__init__.py src/agents/scout.py tests/test_scout.py
git commit -m "feat(scout): add Global Document Scout and multi-page SectionWindow segmenter"
```

---

### Task 6: Inner ReAct Agent (`Act`) & Outer Goal-Verification Critic (`Observe & Decide`)

**Files:**
- Create: `src/agents/section_react_agent.py`, `src/agents/critic_harness.py`
- Test: `tests/test_loop_components.py`

**Interfaces:**
- Consumes: `SectionWindow`, `AgentToolWorkbench`, `AgentLLMProtocol`, `SectionExecutionTrace`, `OuterLoopFeedback`
- Produces:
  - `async def run_inner_react_round(window: SectionWindow, workbench: AgentToolWorkbench, llm: AgentLLMProtocol, trace: SectionExecutionTrace, prior_feedback: OuterLoopFeedback | None = None, max_tool_steps: int = 10) -> tuple[SectionRequirementContract | None, list[EligibilityGateRule]]`
  - `async def verify_section_goal(window: SectionWindow, candidate: SectionRequirementContract | None, gates: list[EligibilityGateRule], workbench: AgentToolWorkbench, llm: AgentLLMProtocol, round_index: int, run_llm_critic: bool = True) -> OuterLoopFeedback`

- [ ] **Step 1: Write failing tests in `tests/test_loop_components.py`**

```python
import pytest
from src.agents.critic_harness import run_deterministic_goal_checks
from src.agents.scout import SectionWindow
from src.contracts.section import SectionRequirementContract, SemanticEvidenceSpec


def test_deterministic_goal_check_flags_missed_table_caption_and_suggests_docling_tool():
    win = SectionWindow(
        section_code="A.9", parent_code="A", title="Faculty Members", node_kind="FILLABLE_SECTION",
        marks=None, start_page=6, end_page=6, initial_text="Table No. A9: No. of faculty members",
        table_captions_seen=["Table No. A9"], has_worked_examples=False, is_eligibility_candidate=False,
    )
    incomplete = SectionRequirementContract(
        section_code="A.9", title="Faculty Members", source_pages=[6],
        evidence_spec=SemanticEvidenceSpec(
            intent_summary="Faculty count by dept",
            expected_evidence_artifacts=["Department faculty roster"],
            mandatory_dimensions=["Professors, Associate, Assistant across CAY..CAYm2"],
            entity_grain="DEPARTMENT",
        ),
        blueprints=[],  # Missed Table A9!
    )
    errors, suggested_tools = run_deterministic_goal_checks(win, incomplete, gates=[], page_texts={6: win.initial_text})
    assert any("Table No. A9" in e for e in errors)
    assert "detect_tables_docling" in suggested_tools
```

- [ ] **Step 2: Run test to verify failure**

Run: `.\.venv\Scripts\pytest tests/test_loop_components.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `src/agents/section_react_agent.py` and `src/agents/critic_harness.py`**

- `section_react_agent.py`: Drives the inner `Act → Tool → Observe` loop where the LLM autonomously picks tools from `AgentToolWorkbench` until calling `submit_section_contract` (or `max_tool_steps`), deduplicating identical `(tool_name, args)` calls so it cannot spin in place.
- `critic_harness.py`: Runs deterministic goal checks (missing table blueprints when captions exist, dummy `"_evidence"` strings, header span mismatches, `simpleeval` AST/worked-example failures, ungrounded gate quotes) + independent multimodal LLM Critic review, returning `OuterLoopFeedback` with concrete `suggested_next_tools`.

- [ ] **Step 4: Run test to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_loop_components.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add src/agents/section_react_agent.py src/agents/critic_harness.py tests/test_loop_components.py
git commit -m "feat(loop): add inner autonomous tool-selecting ReAct agent and outer Goal-Verification Critic"
```

---

### Task 7: LangGraph Nested Loop-Engineering Harness & SHA-Validated Checkpoints

**Files:**
- Create: `src/agents/loop_graph.py`
- Test: `tests/test_loop_engineering_graph.py`

**Interfaces:**
- Consumes: `run_inner_react_round`, `verify_section_goal`, `SectionWindow`, `PerceptionStore`, `AgentLLMProtocol`
- Produces:
  - `async def run_section_loop_engineered(window: SectionWindow, pdf_sha256: str, pdf_filename: str, global_context: GlobalFrameworkContext, store: PerceptionStore, llm: AgentLLMProtocol, checkpoint_dir: Path | None = None, max_outer_rounds: int = 3) -> tuple[SectionRequirementContract, list[EligibilityGateRule], SectionExecutionTrace]`

- [ ] **Step 1: Write failing tests in `tests/test_loop_engineering_graph.py` (proving `Act → Observe → Decide → Repeat` self-heals a Round-1 defect using tools on Round 2, plus Review Focus #4 circuit breaker & stale-SHA checkpoint invalidation)**

```python
from pathlib import Path
import pytest
from src.agents.loop_graph import load_valid_checkpoint, run_section_loop_engineered, save_checkpoint


def test_checkpoint_invalidated_on_pdf_sha_change(tmp_path: Path):
    cp = tmp_path / "sec_5_3.json"
    save_checkpoint(cp, pdf_sha256="sha_v1", schema_version="2.0", payload={"verified": True})
    assert load_valid_checkpoint(cp, pdf_sha256="sha_v1", schema_version="2.0") == {"verified": True}
    assert load_valid_checkpoint(cp, pdf_sha256="sha_v2", schema_version="2.0") is None
```

*(Also include an async mock-LLM graph test where Round 1 submits `AF1 + AF2*0.6...` without `/ RF1`, `Observe` fails Case 2 worked example and suggests `view_pdf_region_image` + `test_formula_python`, Round 2 calls both tools, fixes the formula, and exits `VERIFIED` with `trace.self_healed == True`.)*

- [ ] **Step 2: Run test to verify failure**

Run: `.\.venv\Scripts\pytest tests/test_loop_engineering_graph.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `src/agents/loop_graph.py`**

Compile the cyclic `LangGraph` `StateGraph` (`act_react_node -> observe_verify_node -> decide_edge`: `"verified" -> END`, `"repeat" -> act_react_node`, `"circuit_break" -> mark NEEDS_HUMAN_REVIEW -> END`) with SHA-256 checkpoint persistence.

- [ ] **Step 4: Run test to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_loop_engineering_graph.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add src/agents/loop_graph.py tests/test_loop_engineering_graph.py
git commit -m "feat(langgraph): wire nested Act-Observe-Decide-Repeat StateGraph with SHA checkpoints"
```

---

### Task 8: Cross-Section Variable Graph Linker & Incremental Multi-PDF Bundle Merger

**Files:**
- Create: `src/agents/global_linker.py`
- Test: `tests/test_global_linker.py`

**Interfaces:**
- Consumes: `GlobalFrameworkContext`, `SectionRequirementContract`, `EligibilityGateRule`, `SectionExecutionTrace`
- Produces:
  - `link_and_audit_bundle(context: GlobalFrameworkContext, sections: list[SectionRequirementContract], gates: list[EligibilityGateRule], traces: dict[str, SectionExecutionTrace]) -> FrameworkBundleContract`
  - `merge_companion_into_bundle(existing: FrameworkBundleContract, companion_sections: list[SectionRequirementContract], companion_gates: list[EligibilityGateRule], companion_traces: dict[str, SectionExecutionTrace]) -> FrameworkBundleContract`

- [ ] **Step 1: Write failing tests in `tests/test_global_linker.py` (`RF = S/20` vs `RDF = DS/20` resolution, `1000`-mark sum check, and conflicting multi-PDF gate -> `NEEDS_HUMAN_REVIEW`)**

```python
from src.agents.global_linker import merge_gate_rules
from src.contracts.common import ProvenanceSpan
from src.contracts.eligibility import EligibilityGateRule


def test_conflicting_companion_pdf_thresholds_flag_needs_human_review():
    g1 = EligibilityGateRule(
        rule_code="PQ_SFR", title="SFR", category="FACULTY", mandatory=True,
        linked_variables=["avg_sfr"], pass_expression="avg_sfr <= 25.0",
        provenance=ProvenanceSpan(pdf_filename="sar.pdf", page_number=32, verbatim_quote="SFR <= 25:1"),
    )
    g2 = EligibilityGateRule(
        rule_code="PQ_SFR", title="SFR", category="FACULTY", mandatory=True,
        linked_variables=["avg_sfr"], pass_expression="avg_sfr <= 20.0",
        provenance=ProvenanceSpan(pdf_filename="pq_manual.pdf", page_number=2, verbatim_quote="SFR <= 20:1"),
    )
    merged, issues = merge_gate_rules([g1], [g2])
    assert any(i.code == "CONFLICTING_GATE_RULE" for i in issues)
    assert any(r.verification_status == "NEEDS_HUMAN_REVIEW" for r in merged)
```

- [ ] **Step 2: Run test to verify failure**

Run: `.\.venv\Scripts\pytest tests/test_global_linker.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `src/agents/global_linker.py`**

Link `imports_variables` to `exports_variables` across sections and eligibility gates (prioritizing explicit section references like `as per section 5.1`, preserving `5.1.S -> RF` vs `5.1.DS -> RDF`), validate criterion marks against `total_marks_target`, and merge incremental companion PDFs safely.

- [ ] **Step 4: Run test to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_global_linker.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add src/agents/global_linker.py tests/test_global_linker.py
git commit -m "feat(linker): add cross-section variable graph linker and conflict-safe multi-PDF bundle merger"
```

---

### Task 9: Isolated Sandbox Triple Store & Drop-In Niriksha V2 Adapter

**Files:**
- Create: `src/storage/__init__.py`, `src/storage/triple_store.py`, `src/adapters/__init__.py`, `src/adapters/niriksha_v2_adapter.py`
- Test: `tests/test_storage_and_adapter.py`

**Interfaces:**
- Consumes: `FrameworkBundleContract`
- Produces:
  - `SandboxTripleStore` (`save_bundle`, `load_bundle`)
  - `to_niriksha_template_fields(bundle: FrameworkBundleContract) -> list[dict[str, Any]]`
  - `to_niriksha_pre_qualifier_pack(bundle: FrameworkBundleContract) -> dict[str, Any]`

- [ ] **Step 1: Write failing tests in `tests/test_storage_and_adapter.py`**

```python
import pytest
from src.adapters.niriksha_v2_adapter import to_niriksha_template_fields
from src.storage.triple_store import SandboxTripleStore


@pytest.mark.asyncio
async def test_triple_store_roundtrip_and_adapter_emits_real_semantic_requirements(tmp_path, sample_bundle_fixture):
    store = SandboxTripleStore(base_dir=tmp_path)
    receipt = await store.save_bundle(sample_bundle_fixture)
    assert receipt["qdrant_template_points"] == len(sample_bundle_fixture.sections)

    loaded = await store.load_bundle(sample_bundle_fixture.context.framework_code)
    fields = to_niriksha_template_fields(loaded)
    sec_2_2 = next(f for f in fields if f["section_code"] == "2.2")
    assert "sec_2_2_evidence" not in sec_2_2["source_requirements"]["expected_doc_types"]
```

- [ ] **Step 2: Run test to verify failure**

Run: `.\.venv\Scripts\pytest tests/test_storage_and_adapter.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `src/storage/triple_store.py` and `src/adapters/niriksha_v2_adapter.py`**

Persist Canonical JSON in `sandbox_data/vault/`, relational rows in async SQLite (`sandbox_data/sandbox.db`), and 768-dim `BAAI/bge-base-en-v1.5` embeddings in local-disk `QdrantClient(path=...)` (`template_field_vectors` + `pre_qualifier_template_vectors`).

- [ ] **Step 4: Run test to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_storage_and_adapter.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add src/storage/ src/adapters/ tests/test_storage_and_adapter.py
git commit -m "feat(storage-adapter): add isolated SandboxTripleStore and Niriksha V2 schema adapter"
```

---

### Task 10: Lecture 17 & 18 AI Evaluation Pipeline (Golden Dataset, Trace Checks, 5-Rubric LLM Judge & Human HTML Scorecard)

**Files:**
- Create: `src/evals/__init__.py`, `src/evals/golden_schema.py`, `src/evals/deterministic_checks.py`, `src/evals/llm_judge.py`, `src/evals/runner.py`, `src/evals/html_scorecard.py`
- Create: `tests/fixtures/golden_dataset_nba.json`, `tests/fixtures/make_companion_pq_pdf.py`
- Test: `tests/test_eval_pipeline.py`

**Interfaces:**
- Consumes: `FrameworkBundleContract`, `SectionExecutionTrace`, `AgentLLMProtocol`
- Produces:
  - `GoldenEvalCase` (`case_id`, `category: Literal["normal", "edge", "out_of_scope", "adversarial"]`, `section_code`, `expected_behavior`, `expected_leaf_columns: int | None`, `expected_tools_any_of: list[str]`, `forbidden_as_fillable: bool`, `must_pass_worked_example: bool`)
  - `JudgeRubricScores` (`relevance: int`, `correctness: int`, `faithfulness: int`, `helpfulness: int`, `hallucination_free: int`, `reasoning: str` — all `1..5`)
  - `async def evaluate_bundle_against_golden(bundle: FrameworkBundleContract, golden_path: Path, judge_llm: AgentLLMProtocol, min_rubric_score: int = 4, baseline_old_niriksha: dict | None = None) -> SuiteEvalReport`
  - `render_human_eval_scorecard_html(report: SuiteEvalReport, bundle: FrameworkBundleContract, out_path: Path) -> Path`

- [ ] **Step 1: Write failing tests in `tests/test_eval_pipeline.py` (including Review Focus #5: `5/5` LLM Judge score MUST NOT pass if deterministic code/trace check fails)**

```python
import pytest
from src.evals.golden_schema import DeterministicEvalResult, JudgeRubricScores
from src.evals.runner import compute_final_case_pass


def test_failed_deterministic_or_tool_trace_check_blocks_pass_even_with_perfect_judge_scores():
    det_fail = DeterministicEvalResult(
        schema_pass=True, columns_pass=True, math_pass=True, quote_pass=True,
        tool_trace_pass=False, failure_reasons=["Expected view_pdf_region_image in trace for 2D fraction Section 5.3"],
    )
    perfect_judge = JudgeRubricScores(
        relevance=5, correctness=5, faithfulness=5, helpfulness=5, hallucination_free=5, reasoning="Looks great",
    )
    assert compute_final_case_pass(det_fail, perfect_judge, min_score=4) is False
```

- [ ] **Step 2: Run test to verify failure**

Run: `.\.venv\Scripts\pytest tests/test_eval_pipeline.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Author `tests/fixtures/golden_dataset_nba.json` (all 4 Lecture-17 classes across the toughest NBA pages), `make_companion_pq_pdf.py`, and `src/evals/{golden_schema,deterministic_checks,llm_judge,runner,html_scorecard}.py`**

Include explicit `1–5` rubrics for `relevance`, `correctness`, `faithfulness`, `helpfulness`, and `hallucination_free`, pairwise Old-Niriksha vs. New-Agent comparison support, and a self-contained Human Evaluation & Loop-Replay HTML Dashboard showing plain-English verdicts, tool calls, and `Attempt 1 -> Critic -> Attempt 2` self-healing timelines.

- [ ] **Step 4: Run test to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_eval_pipeline.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add src/evals/ tests/fixtures/ tests/test_eval_pipeline.py
git commit -m "feat(evals): add Lecture 17/18 Golden Dataset, deterministic+trace checks, 5-rubric LLM judge, and Human HTML Scorecard"
```

---

### Task 11: Sandbox Document Gateway Studio UI (`FastAPI` + Split-Pane Inspector), CLI & Live Verification

**Files:**
- Create: `src/api.py`, `src/ui/gateway_studio.html`, `src/cli.py`, `tests/test_gateway_api.py`, `tests/benchmark_pillar1_live.py`

**Interfaces:**
- Consumes: Tasks 1–10
- Produces:
  - FastAPI app (`src/api.py`) serving `http://localhost:8090`:
    - `GET /` -> `gateway_studio.html` (Split-pane Document Gateway Studio matching Niriksha's `DocumentGatewayStudio`: Upload PDF + Page-Slice selector + Live SSE agent loop stream; Left-pane PDF page & bbox highlighter; Right-pane Section Tree + Semantic Contract, Rendered Merged Table & Live Formula Tester, Agent Loop/Tool Trace Replay, Human Override & 1-click Run Eval / Save-to-Golden)
    - `POST /api/bundles/ingest` (supports optional `page_range="6,14,35"` for fast 15-second vertical-slice visual verification or full PDF)
    - `POST /api/bundles/{framework_code}/attach` (companion Pre-Qualifier PDF)
    - `GET /api/bundles/{framework_code}` & `GET /api/bundles/{framework_code}/pages/{page_no}/image`
    - `POST /api/bundles/{framework_code}/override` & `POST /api/bundles/{framework_code}/promote-golden`
    - `POST /api/bundles/{framework_code}/eval`
  - CLI commands: `python -m src.cli serve` (opens Studio UI on port `8090`), `ingest`, `attach`, `eval`.

- [ ] **Step 1: Write `tests/test_gateway_api.py` testing FastAPI Studio endpoints (`GET /`, page image serving, bundle inspection, formula dry-run, and golden promotion) + `tests/benchmark_pillar1_live.py`**

```python
from fastapi.testclient import TestClient
from src.api import create_app


def test_gateway_studio_ui_and_health_endpoints_load(tmp_path):
    app = create_app(data_dir=tmp_path)
    client = TestClient(app)
    res = client.get("/")
    assert res.status_code == 200
    assert "Document Gateway" in res.text
    assert client.get("/api/health").json()["model"] == "muse-glimmer-1.5-30b"
```

- [ ] **Step 2: Run test to verify failure**

Run: `.\.venv\Scripts\pytest tests/test_gateway_api.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.api'`

- [ ] **Step 3: Implement `src/api.py`, `src/ui/gateway_studio.html`, `src/cli.py`, and `tests/benchmark_pillar1_live.py`**

Build the self-contained split-pane Studio UI (`gateway_studio.html`) and FastAPI endpoints, then run the full test suite:
`.\.venv\Scripts\pytest -v`
Expected: All unit, perception, loop-engineering, storage, adapter, eval, and Studio API tests PASS.

- [ ] **Step 4: Commit**

```powershell
git add src/api.py src/ui/gateway_studio.html src/cli.py tests/test_gateway_api.py tests/benchmark_pillar1_live.py
git commit -m "feat(studio-ui): add Sandbox Document Gateway Studio UI, FastAPI server, and live eval CLI"
```

---

## Milestone Rollout Strategy (De-Risking Execution — Proof Before Full Scale)

To prove accuracy early with your own eyes before scaling across all 62 pages:
1. **Milestone A (Vertical Slice Proof — Tasks 1–7 + minimal Studio UI preview):** Upload the real NBA PDF with `page_range="6,14,35"` in the browser and verify **Page 6 borderless `Table A9`**, **Page 14 narrative `Sec 2.2`**, and **Page 35 2D fraction `Sec 5.3`** live on `muse-glimmer-1.5-30b`!
2. **Milestone B (Full Graph, Storage & Evals — Tasks 8–11):** Enable cross-section variable linking (`RF` vs `RDF`), Sandbox Triple Store, Niriksha V2 adapter, Golden Dataset LLM-Judge Scorecard, and full 62-page + companion Pre-Qualifier ingestion.
