# Pillar 1: Unified Agentic Template & Pre-Qualifier Ingestion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a self-verifying, framework-agnostic Agentic Template & Pre-Qualifier Ingestion Engine in `niriksha_agent_lab` that extracts complete `TemplateRequirementContract` and `EligibilityGateContract` bundles while strictly obeying RunPod `Qwen3-VL-8B`'s 8K/1,024-token physics envelope.

**Architecture:** Stage 0 deterministically caches `PyMuPDF` geometry, `Docling` borderless/ruled table grids, and `<= 1024px` PNG region crops. A chunked Document Scout maps global marks, time clocks, reference annexures, and section windows; a per-section checkpointed `LangGraph` subgraph runs four micro-turns (`<= 5,500` input / `<= 900` output tokens each) with deterministic Python + targeted visual Critic retry loops (`max_attempts = 3`), followed by a deterministic cross-section variable linker, isolated Sandbox Triple Store, and drop-in Niriksha V2 adapter.

**Tech Stack:** Python 3.11+, `pydantic>=2.7`, `langgraph`, `pymupdf`, `docling`, `simpleeval`, `httpx`, `tenacity`, `Pillow`, `sqlalchemy[asyncio]`, `aiosqlite`, `qdrant-client` (local disk mode), `fastembed` (`BAAI/bge-base-en-v1.5`), `pytest`, `pytest-asyncio`.

**Spec:** `D:\Jai\Projects\EKAMVISTAR\niriksha_agent_lab\docs\specs\2026-12-21-pillar1-template-ingestion-design.md`

## Global Constraints

- **Workspace Isolation:** All code, caches, SQLite DBs, and local Qdrant files live strictly under `D:\Jai\Projects\EKAMVISTAR\niriksha_agent_lab`. Zero writes or network calls to `EkamVistar_Niriksha` DBs or company RunPod (`*.runpod.net`).
- **RunPod-8K-Safe Envelope (`RunPodBudgetGuard`):** Every LLM call must satisfy `input_tokens <= 5500`, `max_output_tokens <= 900`, `images_count <= 1`, `image_max_edge_px <= 1024`, and `concurrency <= 2` (`asyncio.Semaphore(2)`).
- **Zero Framework Hardcoding:** No NBA-specific regexes, YAML profiles, or `booklet_cards.json` overrides inside `src/`. NBA appears only in test assertions against `real_samples/templates/2-SAR-UG-EG-T1_1 August 2024_revised_Format_20240801144723 (2) (1).pdf`.
- **Deterministic Math & Grounding:** LLMs never evaluate arithmetic (`simpleeval` AST only), never invent eligibility rules without a Python-verified verbatim quote on the page, and never silently mark failed Critic checks as `"VERIFIED"`.

## Review Focus

1. **Accidental company RunPod URL copied into sandbox `.env`:** `RunPodBudgetGuard` must raise `SandboxSafetyError` if `base_url` contains `runpod.net` while `SANDBOX_BLOCK_RUNPOD=True` (pinned in Task 2).
2. **Division-by-zero in extracted formulas (`AF1 / RF1` when `RF1 == 0`):** `compile_and_eval_formula` must catch `ZeroDivisionError` and return a structured `MathEvalError` instead of crashing the Critic loop (pinned in Task 3).
3. **Encrypted/empty PDF or degenerate zero-area crop bbox `[x, y, x, y]`:** `PerceptionStore` must raise `TemplatePerceptionError` on encrypted/0-page PDFs and expand degenerate bboxes to at least `16x16` points before rendering PNGs (pinned in Task 4).
4. **Line-wrapped/hyphenated PDF text breaking verbatim quote checks (`"auto-\nnomous"` vs `"autonomous"`):** Quote verifier must normalize soft hyphens, line-break hyphens, ligatures, and whitespace runs while still rejecting fabricated numbers (pinned in Task 7).
5. **Stale per-section checkpoints reused after PDF file changes:** Checkpoints must validate `pdf_sha256` and `schema_version` on load, invalidating stale files automatically (pinned in Task 8).

---

## Planned File Structure (`D:\Jai\Projects\EKAMVISTAR\niriksha_agent_lab\`)

```text
niriksha_agent_lab/
├── pyproject.toml
├── .env.example
├── .gitignore
├── src/
│   ├── __init__.py
│   ├── config.py                         # SandboxSettings (env, paths, RunPod 8K limits)
│   ├── contracts/
│   │   ├── __init__.py
│   │   ├── common.py                     # ProvenanceSpan, TimeClockSpec, ReferenceKnowledgeBlock, GlobalFrameworkContext
│   │   ├── section.py                    # SemanticEvidenceSpec, TableOrFormBlueprint, VariableAndMathContract, SectionRequirementContract
│   │   ├── eligibility.py                # EligibilityGateRule, EligibilityGateContract, FrameworkBundleContract
│   │   └── wires.py                      # Compact <=850-token LLM wire schemas + deterministic expanders
│   ├── gateway/
│   │   ├── __init__.py
│   │   ├── budget_guard.py               # RunPodBudgetGuard, image downscaler, RunPod URL blocker
│   │   └── llm_client.py                 # LLMClientProtocol, OpenAICompatSandboxGateway (Semaphore(2) + RPM pacer)
│   ├── tools/
│   │   ├── __init__.py
│   │   └── math_sandbox.py               # simpleeval AST compiler, clamps/step-brackets, worked-example runner
│   ├── perception/
│   │   ├── __init__.py
│   │   └── pdf_cache.py                  # Stage 0: PyMuPDF + Docling + safe PNG cropper + SHA-256 disk cache
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── scout.py                      # Agent 1: Chunked TOC/summary/annexure scout + SectionWindow slicer
│   │   ├── table_loop.py                 # Turns 2A & 2B: Multimodal table/form builder, page stitcher & Table Critic
│   │   ├── semantic_and_math_loop.py     # Turns 3A, 3B, 3C & 4: Semantic evidence, visual formula compiler, Math Critic & Gates
│   │   ├── section_graph.py              # LangGraph bounded section subgraph + SHA-validated disk checkpoints
│   │   └── global_linker.py              # Stage 5: Cross-section variable linker, marks audit, incremental attach & HTML report
│   ├── storage/
│   │   ├── __init__.py
│   │   └── triple_store.py               # Isolated Vault JSON + async SQLite + QdrantClient(path=...)
│   ├── adapters/
│   │   ├── __init__.py
│   │   └── niriksha_v2_adapter.py        # Deterministic converter to Niriksha TemplateFieldSchema & PreQualifierRuleSetSchema
│   └── cli.py                            # CLI runner (ingest, attach, report)
└── tests/
    ├── fixtures/
    │   └── make_companion_pq_pdf.py      # Generates deterministic 2-page Pre-Qualifier companion PDF fixture
    ├── test_contracts.py
    ├── test_gateway_budget.py
    ├── test_math_sandbox.py
    ├── test_perception_real_nba.py
    ├── test_scout.py
    ├── test_table_loop.py
    ├── test_semantic_and_math_loop.py
    ├── test_bundle_linker.py
    ├── test_storage_and_adapter.py
    ├── benchmark_pillar1_gold.py         # Fast 10-page gold benchmark on real 62-page NBA PDF
    └── benchmark_pillar1_full.py         # Checkpointed full 62-page + companion bundle benchmark
```

---

### Task 1: Sandbox Packaging, Configuration & Core Pydantic Contracts

**Files:**
- Create: `pyproject.toml`, `.env.example`, `.gitignore`, `src/__init__.py`, `src/config.py`
- Create: `src/contracts/__init__.py`, `src/contracts/common.py`, `src/contracts/section.py`, `src/contracts/eligibility.py`, `src/contracts/wires.py`
- Test: `tests/test_contracts.py`

**Interfaces:**
- Consumes: None (foundation layer).
- Produces:
  - `get_settings() -> SandboxSettings` (`src/config.py`)
  - Full contracts: `GlobalFrameworkContext`, `SectionRequirementContract`, `SemanticEvidenceSpec`, `TableOrFormBlueprint`, `MetaTableSpec`, `CompiledFormulaSpec`, `WorkedExampleTest`, `VariableAndMathContract`, `EligibilityGateRule`, `EligibilityGateContract`, `FrameworkBundleContract`
  - Compact wires & expanders (`src/contracts/wires.py`):
    - `expand_compact_table(wire: CompactTableWire, page_span: list[int]) -> TableOrFormBlueprint`
    - `expand_compact_math(wire: CompactMathWire) -> VariableAndMathContract`

- [ ] **Step 1: Create `pyproject.toml`, `.gitignore`, `.env.example`, and write failing contract tests in `tests/test_contracts.py`**

```python
from src.contracts.wires import CompactTableWire, expand_compact_table


def test_expand_compact_merged_header_table_preserves_parent_child_columns():
    wire = CompactTableWire(
        table_id="A9",
        caption="Table No. A9: No. of faculty members",
        archetype="repeating_entity_table",
        header_rows=[
            ["S.N.", "Department", "CAY", "CAY", "CAYm1", "CAYm1"],
            ["S.N.", "Department", "Professors", "Assoc Prof", "Professors", "Assoc Prof"],
        ],
        col_types=["int", "str", "int", "int", "int", "int"],
    )
    bp = expand_compact_table(wire, page_span=[6])
    assert [c.label for c in bp.leaf_columns] == [
        "S.N.",
        "Department",
        "CAY - Professors",
        "CAY - Assoc Prof",
        "CAYm1 - Professors",
        "CAYm1 - Assoc Prof",
    ]
    assert bp.archetype == "repeating_entity_table"
```

- [ ] **Step 2: Create `.venv`, install dependencies, and run test to verify failure**

Run (in `D:\Jai\Projects\EKAMVISTAR\niriksha_agent_lab`):
`python -m venv .venv; .\.venv\Scripts\pip install -e ".[dev]"; .\.venv\Scripts\pytest tests/test_contracts.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.contracts'`

- [ ] **Step 3: Implement `src/config.py` and `src/contracts/{common,section,eligibility,wires}.py`**

Define all 5 archetypes (`"repeating_entity_table"`, `"banded_repeating_table"`, `"repeating_with_formula_footer"`, `"fixed_variable_matrix"`, `"structured_form_fields"`), `MetaTableSpec`, `VerificationIssue`, and compact wire expanders that join multi-row parent/child headers cleanly when leaf names repeat across groups.

- [ ] **Step 4: Run contract tests to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_contracts.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add pyproject.toml .env.example .gitignore src/ tests/test_contracts.py
git commit -m "feat(contracts): add sandbox config, Pillar 1 Pydantic contracts, and compact wire expanders"
```

---

### Task 2: `RunPodBudgetGuard` & Free-Tier `SandboxLLMGateway`

**Files:**
- Create: `src/gateway/__init__.py`, `src/gateway/budget_guard.py`, `src/gateway/llm_client.py`
- Test: `tests/test_gateway_budget.py`

**Interfaces:**
- Consumes: `SandboxSettings` (`src/config.py`)
- Produces:
  - `BudgetViolationError`, `SandboxSafetyError`
  - `prepare_and_guard_request(messages: list[dict], max_output_tokens: int, image_png: bytes | None, settings: SandboxSettings) -> list[dict]`
  - `class LLMClientProtocol(Protocol)` with `async def generate_structured(self, *, system_prompt: str, user_prompt: str, response_model: type[T], image_png: bytes | None = None, max_output_tokens: int = 750, temperature: float = 0.1) -> T`
  - `class OpenAICompatSandboxGateway(LLMClientProtocol)`

- [ ] **Step 1: Write failing tests in `tests/test_gateway_budget.py` (including Review Focus #1)**

```python
import io
import pytest
from PIL import Image
from src.config import SandboxSettings
from src.gateway.budget_guard import (
    BudgetViolationError,
    SandboxSafetyError,
    assert_safe_sandbox_url,
    downscale_png_bytes,
    prepare_and_guard_request,
)


def test_blocks_company_runpod_url_in_sandbox():
    cfg = SandboxSettings(SANDBOX_BLOCK_RUNPOD=True)
    with pytest.raises(SandboxSafetyError):
        assert_safe_sandbox_url("https://dqs796zaw1oyvi-8080.proxy.runpod.net/v1", cfg)


def test_rejects_prompt_or_output_exceeding_runpod_8k_budget():
    cfg = SandboxSettings()
    with pytest.raises(BudgetViolationError):
        prepare_and_guard_request([{"role": "user", "content": "hi"}], max_output_tokens=1024, image_png=None, settings=cfg)
    huge = "word " * 6000
    with pytest.raises(BudgetViolationError):
        prepare_and_guard_request([{"role": "user", "content": huge}], max_output_tokens=600, image_png=None, settings=cfg)


def test_downscales_large_crop_to_1024px_max_edge():
    img = Image.new("RGB", (2400, 1200), color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    resized = Image.open(io.BytesIO(downscale_png_bytes(buf.getvalue(), max_edge=1024)))
    assert max(resized.size) == 1024
```

- [ ] **Step 2: Run test to verify failure**

Run: `.\.venv\Scripts\pytest tests/test_gateway_budget.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `src/gateway/budget_guard.py` and `src/gateway/llm_client.py`**

Enforce `max_output_tokens <= 900`, conservative token estimation (`ceil(chars / 3.2) + (1100 if image else 0) <= 5500`), single-image-only enforcement, `asyncio.Semaphore(2)`, configurable RPM pacing interval for free-tier keys, and JSON-schema structured parsing into `response_model` with 1 automatic JSON-repair retry if an OpenAI-compatible provider returns markdown fences.

- [ ] **Step 4: Run test to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_gateway_budget.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add src/gateway/ tests/test_gateway_budget.py
git commit -m "feat(gateway): add RunPodBudgetGuard and OpenAI-compatible free-tier SandboxLLMGateway"
```

---

### Task 3: Deterministic `simpleeval` Math Compiler & Worked-Example Runner

**Files:**
- Create: `src/tools/__init__.py`, `src/tools/math_sandbox.py`
- Test: `tests/test_math_sandbox.py`

**Interfaces:**
- Consumes: `CompiledFormulaSpec`, `ScoringBracket`, `WorkedExampleTest` (`src/contracts/section.py`)
- Produces:
  - `MathEvalError`
  - `validate_formula_ast(expression: str) -> list[str]` (returns referenced variable names or raises `MathEvalError`)
  - `compile_and_eval_formula(expression: str, variables: dict[str, float | int | bool]) -> float | bool`
  - `run_worked_example(formula: CompiledFormulaSpec, example: WorkedExampleTest) -> WorkedExampleTest`

- [ ] **Step 1: Write failing tests in `tests/test_math_sandbox.py` (including NBA Page 35 Cadre fraction, Page 26 floor clamp, and Review Focus #2 zero-division)**

```python
import pytest
from src.contracts.section import CompiledFormulaSpec, WorkedExampleTest
from src.tools.math_sandbox import MathEvalError, compile_and_eval_formula, run_worked_example


def test_nba_page35_cadre_2d_fraction_with_cap_and_zero_guard():
    expr = "0 if (AF1 == 0 and AF2 == 0) else min(25.0, ((AF1 / RF1) + ((AF2 / RF2) * 0.6) + ((AF3 / RF3) * 0.4)) * 12.5)"
    spec = CompiledFormulaSpec(target_symbol="cadre_marks", expression=expr)
    case2 = WorkedExampleTest(
        label="Page 35 Case 2",
        inputs={"AF1": 1, "RF1": 1, "AF2": 4, "RF2": 2, "AF3": 8, "RF3": 9},
        expected_output=25.0,
    )
    res = run_worked_example(spec, case2)
    assert res.passed is True
    assert res.computed_output == 25.0
    assert compile_and_eval_formula(expr, {"AF1": 0, "RF1": 1, "AF2": 0, "RF2": 2, "AF3": 8, "RF3": 9}) == 0


def test_page26_placement_floor_override_and_zero_division_guard():
    expr = "((X + Y + Z) / max(FS, N + N2)) * 100.0"
    assert round(compile_and_eval_formula(expr, {"X": 80, "Y": 10, "Z": 2, "FS": 110, "N": 120, "N2": 10}), 2) == 70.77
    with pytest.raises(MathEvalError, match="division by zero"):
        compile_and_eval_formula("AF1 / RF1", {"AF1": 2, "RF1": 0})
```

- [ ] **Step 2: Run test to verify failure**

Run: `.\.venv\Scripts\pytest tests/test_math_sandbox.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `src/tools/math_sandbox.py`**

Wrap `simpleeval.SimpleEval` allowing only arithmetic, comparisons, boolean ops, ternary `IfExp`, and safe whitelist functions (`min`, `max`, `round`, `abs`, `sum`, `avg`), catching `ZeroDivisionError` and disallowed AST nodes cleanly as `MathEvalError`.

- [ ] **Step 4: Run test to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_math_sandbox.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add src/tools/ tests/test_math_sandbox.py
git commit -m "feat(math): add simpleeval formula compiler and worked-example unit test runner"
```

---

### Task 4: Stage 0 Hybrid PDF Perception & SHA-256 Disk Cache (`PyMuPDF` + `Docling`)

**Files:**
- Create: `src/perception/__init__.py`, `src/perception/pdf_cache.py`
- Test: `tests/test_perception_real_nba.py`

**Interfaces:**
- Consumes: `SandboxSettings` (`src/config.py`), `downscale_png_bytes` (`src/gateway/budget_guard.py`)
- Produces:
  - `TemplatePerceptionError`
  - `DetectedTableCandidate` (`page: int`, `bbox: list[float]`, `caption: str | None`, `grid_cells: list[list[str]]`, `detector: Literal["docling", "pymupdf", "caption_region"]`)
  - `PagePerception` (`page_number: int`, `width: float`, `height: float`, `text_lines: list[dict]`, `tables: list[DetectedTableCandidate]`, `math_regions: list[list[float]]`)
  - `class PerceptionStore`:
    - `ingest_pdf(pdf_path: str) -> str` (returns `pdf_sha256`, caches per-page JSON under `sandbox_data/cache/{sha256}/`)
    - `get_page(pdf_sha256: str, page_number: int) -> PagePerception`
    - `render_crop_png(pdf_sha256: str, page_number: int, bbox: list[float] | None = None, dpi: int = 200) -> bytes`

- [ ] **Step 1: Write failing tests in `tests/test_perception_real_nba.py` (testing Page 6 & Page 29 unruled tables on the real NBA PDF + Review Focus #3)**

```python
import pytest
from pathlib import Path
from src.config import get_settings
from src.perception.pdf_cache import PerceptionStore, TemplatePerceptionError

NBA_PDF = Path(r"D:\Jai\Projects\EKAMVISTAR\niriksha_agent_lab\real_samples\templates\2-SAR-UG-EG-T1_1 August 2024_revised_Format_20240801144723 (2) (1).pdf")


def test_detects_borderless_tables_on_nba_page6_and_page29(tmp_path):
    store = PerceptionStore(cache_dir=tmp_path)
    sha = store.ingest_pdf(str(NBA_PDF), pages=[6, 29, 35])
    p6 = store.get_page(sha, 6)
    p29 = store.get_page(sha, 29)
    assert len(p6.tables) >= 1, "Page 6 Table A9 must be detected even though fitz.find_tables() == 0"
    assert len(p29.tables) >= 1, "Page 29 Table 5A must be detected even though fitz.find_tables() == 0"
    crop = store.render_crop_png(sha, 35, bbox=[100, 200, 100, 200])  # degenerate bbox
    assert crop.startswith(b"\x89PNG")


def test_rejects_corrupt_pdf(tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf")
    store = PerceptionStore(cache_dir=tmp_path)
    with pytest.raises(TemplatePerceptionError):
        store.ingest_pdf(str(bad))
```

- [ ] **Step 2: Run test to verify failure**

Run: `.\.venv\Scripts\pytest tests/test_perception_real_nba.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `src/perception/pdf_cache.py`**

Support optional `pages: list[int] | None` for fast slice ingestion, combine `PyMuPDF` line/word extraction + `Docling` `DocumentConverter` table detection + a deterministic caption-anchored fallback region (`Table No. ...` to next heading/note) so borderless tables are 100% guaranteed to produce a `DetectedTableCandidate` bbox and PNG crop. Clamp degenerate crop bboxes to minimum `16x16` points within `page.rect`.

- [ ] **Step 4: Run test to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_perception_real_nba.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add src/perception/ tests/test_perception_real_nba.py
git commit -m "feat(perception): add Stage 0 PyMuPDF + Docling hybrid table/crop perception cache"
```

---

### Task 5: Micro-Agent 1 — Document Scout & Section Window Segmenter

**Files:**
- Create: `src/agents/__init__.py`, `src/agents/scout.py`
- Test: `tests/test_scout.py`

**Interfaces:**
- Consumes: `PerceptionStore` (`src/perception/pdf_cache.py`), `LLMClientProtocol` (`src/gateway/llm_client.py`), `GlobalFrameworkContext` (`src/contracts/common.py`)
- Produces:
  - `SectionWindow` (`section_code: str`, `parent_code: str | None`, `title: str`, `node_kind: Literal["FILLABLE_SECTION", "PART_HEADER", "UNIT_HEADER", "REFERENCE_ANNEXURE"]`, `marks: float | None`, `start_page: int`, `end_page: int`, `raw_text: str`, `has_worked_examples: bool`, `is_eligibility_candidate: bool`)
  - `async def run_document_scout(pdf_sha256: str, store: PerceptionStore, llm: LLMClientProtocol) -> tuple[GlobalFrameworkContext, list[SectionWindow]]`

- [ ] **Step 1: Write failing tests in `tests/test_scout.py`**

```python
import pytest
from pathlib import Path
from src.agents.scout import build_deterministic_section_windows

NBA_PDF = Path(r"D:\Jai\Projects\EKAMVISTAR\niriksha_agent_lab\real_samples\templates\2-SAR-UG-EG-T1_1 August 2024_revised_Format_20240801144723 (2) (1).pdf")


def test_segments_nba_toc_summary_criteria_and_annexures_correctly(tmp_path):
    from src.perception.pdf_cache import PerceptionStore
    store = PerceptionStore(cache_dir=tmp_path)
    sha = store.ingest_pdf(str(NBA_PDF), pages=[2, 3, 8, 11, 14, 18, 19, 55, 58])
    windows, summary_marks = build_deterministic_section_windows(sha, store)
    codes = {w.section_code: w for w in windows}
    assert summary_marks.get("total") == 1000.0
    assert "1.2.3" in codes
    assert "2.2" in codes
    assert any(w.node_kind == "REFERENCE_ANNEXURE" for w in windows)
```

- [ ] **Step 2: Run test to verify failure**

Run: `.\.venv\Scripts\pytest tests/test_scout.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `src/agents/scout.py`**

Combine deterministic heading/TOC/summary extraction with chunked (`<= 4,000` input tokens) `ScoutChunkWire` LLM micro-calls to extract framework-agnostic `time_clocks` (`CAY`, `LYG`, `CFY`), `total_marks_target`, `reference_dictionaries`, and multi-page `SectionWindow` spans, tagging `"Example for Table..."` blocks inside `has_worked_examples` rather than creating separate fillable sections.

- [ ] **Step 4: Run test to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_scout.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add src/agents/__init__.py src/agents/scout.py tests/test_scout.py
git commit -m "feat(scout): add Micro-Agent 1 document scout and section window segmenter"
```

---

### Task 6: Micro-Turns 2A & 2B — Multimodal Table Builder, Multi-Page Stitcher & Table Critic Loop

**Files:**
- Create: `src/agents/table_loop.py`
- Test: `tests/test_table_loop.py`

**Interfaces:**
- Consumes: `SectionWindow` (`src/agents/scout.py`), `PerceptionStore` (`src/perception/pdf_cache.py`), `LLMClientProtocol` (`src/gateway/llm_client.py`), `CompactTableWire`, `TableCriticWire`, `TableOrFormBlueprint`, `WorkedExampleTest`, `VerificationIssue`
- Produces:
  - `async def run_table_extraction_loop(window: SectionWindow, pdf_sha256: str, store: PerceptionStore, llm: LLMClientProtocol, max_attempts: int = 3) -> tuple[list[TableOrFormBlueprint], list[WorkedExampleTest], list[VerificationIssue], int]`

- [ ] **Step 1: Write failing tests in `tests/test_table_loop.py` (testing Critic self-healing on shifted merged columns & multi-page stitch)**

```python
import pytest
from src.contracts.wires import CompactTableWire, TableCriticWire
from src.agents.table_loop import verify_table_blueprint_python


def test_python_verifier_catches_header_row_width_mismatch_and_triggers_retry():
    bad_wire = CompactTableWire(
        table_id="A9",
        caption="Table A9",
        archetype="repeating_entity_table",
        header_rows=[["S.N.", "Dept", "CAY"], ["S.N.", "Dept", "Prof", "Assoc"]],
        col_types=["int", "str", "int", "int"],
    )
    defects = verify_table_blueprint_python(bad_wire)
    assert any("header_rows[0] has 3 cells, expected 4" in d for d in defects)
```

- [ ] **Step 2: Run test to verify failure**

Run: `.\.venv\Scripts\pytest tests/test_table_loop.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `src/agents/table_loop.py`**

For each non-example table candidate in `SectionWindow`:
1. **Turn 2A:** Pass `1` table PNG crop + Docling compact grid (`<= 4K` tokens) -> `CompactTableWire` (including `MetaTableSpec` dynamic columns/rows/instances and `continues_on_next_page` flag; if `True`, stitch vertically with top table crop of `page + 1`). Extract `"Example for Table..."` tables into `WorkedExampleTest` inputs/outputs instead of fillable blueprints.
2. **Turn 2B (Table Critic):** Run `verify_table_blueprint_python` (equal row widths in `header_rows`, matching `col_types` count, non-empty leaf headers) + 1-crop `TableCriticWire` visual verification. On defects and `attempt < max_attempts`, feed compact defect list back to Turn 2A; after `max_attempts`, emit `VerificationIssue` and mark `NEEDS_HUMAN_REVIEW`.

- [ ] **Step 4: Run test to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_table_loop.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add src/agents/table_loop.py tests/test_table_loop.py
git commit -m "feat(tables): add Turn 2A/2B multimodal table builder, page stitcher, and Table Critic loop"
```

---

### Task 7: Micro-Turns 3A, 3B, 3C & 4 — Semantic Evidence, Visual Formula Compiler, Worked-Example Critic & Grounded Gates

**Files:**
- Create: `src/agents/semantic_and_math_loop.py`
- Test: `tests/test_semantic_and_math_loop.py`

**Interfaces:**
- Consumes: `SectionWindow`, `TableOrFormBlueprint`, `WorkedExampleTest`, `PerceptionStore`, `LLMClientProtocol`, `compile_and_eval_formula`, `run_worked_example` (`src/tools/math_sandbox.py`)
- Produces:
  - `verify_quote_on_pages(quote: str, page_texts: dict[int, str]) -> tuple[bool, int | None]`
  - `async def extract_semantic_evidence(window: SectionWindow, tables: list[TableOrFormBlueprint], llm: LLMClientProtocol) -> SemanticEvidenceSpec`
  - `async def run_formula_and_variable_loop(window: SectionWindow, tables: list[TableOrFormBlueprint], worked_examples: list[WorkedExampleTest], pdf_sha256: str, store: PerceptionStore, llm: LLMClientProtocol, max_attempts: int = 3) -> tuple[VariableAndMathContract, list[VerificationIssue], int]`
  - `async def extract_grounded_eligibility_gates(window: SectionWindow, page_texts: dict[int, str], pdf_filename: str, llm: LLMClientProtocol) -> list[EligibilityGateRule]`

- [ ] **Step 1: Write failing tests in `tests/test_semantic_and_math_loop.py` (including Review Focus #4 line-wrap quote grounding & worked-example critic retry)**

```python
import pytest
from src.agents.semantic_and_math_loop import verify_quote_on_pages


def test_quote_verifier_handles_pdf_line_wrap_hyphenation_but_rejects_invented_numbers():
    pages = {
        3: "Institute should apply for Tier 1 only when fully academically auto-\nnomous as per UGC.",
        32: "zero for average SFR higher than 25:1.",
    }
    ok, page = verify_quote_on_pages("Institute should apply for Tier 1 only when fully academically autonomous", pages)
    assert ok is True and page == 3

    bad_ok, _ = verify_quote_on_pages("At least 20% of faculty must hold a Ph.D. degree", pages)
    assert bad_ok is False
```

- [ ] **Step 2: Run test to verify failure**

Run: `.\.venv\Scripts\pytest tests/test_semantic_and_math_loop.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `src/agents/semantic_and_math_loop.py`**

Implement:
- **Turn 3A:** Text-only `CompactEvidenceWire` extracting real `expected_evidence_artifacts`, `mandatory_dimensions`, `entity_grain`, `required_time_window`, and `scope_and_exclusion_rules` on every fillable section (including table-free sections like `2.2`).
- **Turn 3B & 3C:** Crops tight equation/footnote image (`<= 1024px`) -> `CompactMathWire` -> validates AST in `simpleeval` and executes `worked_examples`. If `AF1 + AF2*0.6...` misses `/ RF1` and fails `Case 2` (`expected 25.0`), Critic feeds exact `computed vs expected` diff back to Turn 3B (`max_attempts = 3`).
- **Turn 4:** Extracts `CompactGateListWire` on eligibility candidate windows, verifies every `pass_expression` in `simpleeval`, and filters strictly through `verify_quote_on_pages` (normalizing `-\n`, whitespace, and PDF ligatures while dropping ungrounded rules).

- [ ] **Step 4: Run test to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_semantic_and_math_loop.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add src/agents/semantic_and_math_loop.py tests/test_semantic_and_math_loop.py
git commit -m "feat(semantic-math): add semantic evidence, visual formula compiler, worked-example critic, and grounded gates"
```

---

### Task 8: Checkpointed Section LangGraph & Stage 5 Global Variable Linker + Incremental Bundle Merger

**Files:**
- Create: `src/agents/section_graph.py`, `src/agents/global_linker.py`
- Test: `tests/test_bundle_linker.py`

**Interfaces:**
- Consumes: Tasks 4–7 interfaces
- Produces:
  - `async def extract_section_with_checkpoint(window: SectionWindow, pdf_sha256: str, pdf_filename: str, checkpoint_dir: Path, store: PerceptionStore, llm: LLMClientProtocol) -> tuple[SectionRequirementContract, list[EligibilityGateRule]]`
  - `link_and_audit_bundle(framework_code: str, context: GlobalFrameworkContext, sections: list[SectionRequirementContract], gates: list[EligibilityGateRule], report_dir: Path | None = None) -> FrameworkBundleContract`
  - `merge_companion_into_bundle(existing: FrameworkBundleContract, new_sections: list[SectionRequirementContract], new_gates: list[EligibilityGateRule]) -> FrameworkBundleContract`

- [ ] **Step 1: Write failing tests in `tests/test_bundle_linker.py` (testing `RF` vs `RDF` variable linking, marks `1000` check, cross-PDF gate conflict -> `NEEDS_HUMAN_REVIEW`, and Review Focus #5 stale checkpoint invalidation)**

```python
from pathlib import Path
from src.agents.section_graph import load_valid_checkpoint, save_checkpoint
from src.agents.global_linker import resolve_cross_section_variables, merge_gate_rules
from src.contracts.eligibility import EligibilityGateRule
from src.contracts.common import ProvenanceSpan


def test_invalidates_checkpoint_when_pdf_sha_changes(tmp_path: Path):
    cp = tmp_path / "sec_5_3.json"
    save_checkpoint(cp, pdf_sha256="sha_old", schema_version="1.0", payload={"ok": True})
    assert load_valid_checkpoint(cp, pdf_sha256="sha_old", schema_version="1.0") == {"ok": True}
    assert load_valid_checkpoint(cp, pdf_sha256="sha_new", schema_version="1.0") is None


def test_conflicting_gates_across_pdfs_flag_needs_human_review():
    g1 = EligibilityGateRule(
        rule_code="PQ_SFR", title="SFR Gate", category="FACULTY", mandatory=True,
        linked_variables=["avg_sfr"], pass_expression="avg_sfr <= 25.0",
        provenance=ProvenanceSpan(pdf_filename="sar.pdf", page_number=32, verbatim_quote="SFR <= 25:1"),
    )
    g2 = EligibilityGateRule(
        rule_code="PQ_SFR", title="SFR Gate", category="FACULTY", mandatory=True,
        linked_variables=["avg_sfr"], pass_expression="avg_sfr <= 20.0",
        provenance=ProvenanceSpan(pdf_filename="manual.pdf", page_number=4, verbatim_quote="SFR <= 20:1"),
    )
    merged, issues = merge_gate_rules([g1], [g2])
    assert any(i.code == "CONFLICTING_GATE_RULE" for i in issues)
    assert any(r.verification_status == "NEEDS_HUMAN_REVIEW" for r in merged)
```

- [ ] **Step 2: Run test to verify failure**

Run: `.\.venv\Scripts\pytest tests/test_bundle_linker.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `src/agents/section_graph.py` and `src/agents/global_linker.py`**

Build the `StateGraph` per section with SHA-keyed JSON checkpoint save/load, deterministic cross-section symbol linker (matching explicit `as per section X` hints first, then unique exported symbol names, preserving `5.1.S -> RF` vs `5.1.DS -> RDF`), marks sum reconciliation against `GlobalFrameworkContext.total_marks_target`, conflict-safe companion bundle merger, and standalone HTML Visual Audit Report writer.

- [ ] **Step 4: Run test to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_bundle_linker.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add src/agents/section_graph.py src/agents/global_linker.py tests/test_bundle_linker.py
git commit -m "feat(graph): add checkpointed section StateGraph, Stage 5 variable linker, and HTML audit report"
```

---

### Task 9: Isolated Sandbox Triple Store, Niriksha V2 Adapter & CLI

**Files:**
- Create: `src/storage/__init__.py`, `src/storage/triple_store.py`, `src/adapters/__init__.py`, `src/adapters/niriksha_v2_adapter.py`, `src/cli.py`
- Test: `tests/test_storage_and_adapter.py`

**Interfaces:**
- Consumes: `FrameworkBundleContract` (`src/contracts/eligibility.py`)
- Produces:
  - `class SandboxTripleStore`:
    - `async def save_bundle(self, bundle: FrameworkBundleContract) -> dict[str, Any]` (persists Vault JSON + SQLite relational rows + local Qdrant vectors in `template_field_vectors` & `pre_qualifier_template_vectors`)
    - `async def load_bundle(self, framework_code: str) -> FrameworkBundleContract`
  - `to_niriksha_template_fields(bundle: FrameworkBundleContract) -> list[dict[str, Any]]`
  - `to_niriksha_pre_qualifier_pack(bundle: FrameworkBundleContract) -> dict[str, Any]`

- [ ] **Step 1: Write failing tests in `tests/test_storage_and_adapter.py`**

```python
import pytest
from src.adapters.niriksha_v2_adapter import to_niriksha_template_fields, to_niriksha_pre_qualifier_pack
from src.storage.triple_store import SandboxTripleStore


@pytest.mark.asyncio
async def test_triple_store_roundtrip_and_niriksha_v2_adapter_eliminates_dummy_doc_types(tmp_path, sample_bundle_fixture):
    store = SandboxTripleStore(base_dir=tmp_path)
    receipt = await store.save_bundle(sample_bundle_fixture)
    assert receipt["qdrant_template_points"] == len(sample_bundle_fixture.sections)

    loaded = await store.load_bundle(sample_bundle_fixture.context.framework_code)
    niriksha_fields = to_niriksha_template_fields(loaded)
    sec_2_2 = next(f for f in niriksha_fields if f["section_code"] == "2.2")
    assert "sec_2_2_evidence" not in sec_2_2["source_requirements"]["expected_doc_types"]
    assert len(sec_2_2["source_requirements"]["mandatory_dimensions"]) >= 3

    pq_pack = to_niriksha_pre_qualifier_pack(loaded)
    assert pq_pack["framework"] == loaded.context.framework_code
```

- [ ] **Step 2: Run test to verify failure**

Run: `.\.venv\Scripts\pytest tests/test_storage_and_adapter.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `src/storage/triple_store.py`, `src/adapters/niriksha_v2_adapter.py`, and `src/cli.py`**

Use `sqlite+aiosqlite` + `QdrantClient(path=str(base_dir / "qdrant_local"))` + `fastembed.TextEmbedding("BAAI/bge-base-en-v1.5")` (768-dim, matching Niriksha's `.env.example`), emit Niriksha-compatible `TemplateFieldSchema` and `PreQualifierRuleSetSchema` dicts, and expose `python -m src.cli ingest` / `attach` / `report`.

- [ ] **Step 4: Run test to verify pass**

Run: `.\.venv\Scripts\pytest tests/test_storage_and_adapter.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add src/storage/ src/adapters/ src/cli.py tests/test_storage_and_adapter.py
git commit -m "feat(storage-adapter): add isolated SandboxTripleStore, Niriksha V2 adapter, and CLI"
```

---

### Task 10: Companion Pre-Qualifier PDF Fixture & Gold-Slice / Full NBA Benchmarks

**Files:**
- Create: `tests/fixtures/make_companion_pq_pdf.py`, `tests/benchmark_pillar1_gold.py`, `tests/benchmark_pillar1_full.py`

**Interfaces:**
- Consumes: Full Pillar 1 pipeline (`src/cli.py`, `src/agents/*`, `src/storage/triple_store.py`, `src/gateway/llm_client.py`)
- Produces: End-to-end automated DoD verification report (`sandbox_data/reports/gold_benchmark_summary.json` + HTML visual report).

- [ ] **Step 1: Create deterministic 2-page Pre-Qualifier companion PDF generator and `tests/benchmark_pillar1_gold.py` asserting all 8 Spec DoD Criteria**

```python
import os
import pytest
from tests.fixtures.make_companion_pq_pdf import build_nba_companion_pq_pdf


@pytest.mark.skipif(not os.getenv("SANDBOX_LLM_API_KEY"), reason="Requires free-tier SANDBOX_LLM_API_KEY in .env")
@pytest.mark.asyncio
async def test_gold_slice_end_to_end_meets_all_8_dod_criteria(tmp_path):
    pq_pdf = build_nba_companion_pq_pdf(tmp_path / "companion_pq.pdf")
    # Runs Gold Slice pages [2, 3, 6, 8, 11, 12, 14, 18, 26, 29, 31, 32, 35, 40, 52, 55] + companion_pq.pdf
    from src.cli import run_gold_benchmark
    summary = await run_gold_benchmark(output_dir=tmp_path)
    assert summary["budget_violations"] == 0
    assert summary["page6_a9_leaf_columns"] == 14
    assert summary["page29_5a_leaf_columns"] == 15
    assert summary["page35_cadre_case1_and_case2_passed"] is True
    assert summary["page26_fs_floor_captured"] is True
    assert summary["rf_vs_rdf_distinguished"] is True
    assert summary["table_1_3_3_1_mapped_under_1_2_3"] is True
    assert summary["sec_2_2_mandatory_dimensions_count"] >= 5
    assert summary["companion_gates_linked_to_variables"] is True
```

- [ ] **Step 2: Run fixture & dry-run check**

Run: `.\.venv\Scripts\pytest tests/benchmark_pillar1_gold.py -v`
Expected: Validated collection (runs full live benchmark when `SANDBOX_LLM_API_KEY` is set in `.env`, skips cleanly otherwise).

- [ ] **Step 3: Implement `tests/fixtures/make_companion_pq_pdf.py`, `tests/benchmark_pillar1_gold.py`, and `tests/benchmark_pillar1_full.py`**

Build the 2-page `PyMuPDF`-drawn Pre-Qualifier fixture (`SFR <= 25:1`, `Ph.D. >= 20%`, `>= 2 Graduated Batches`, `>= 5 Years Approval`, `Regular HOD with Ph.D.`) and wire both the fast 16-page Gold-Slice runner and the checkpointed full 62-page runner with zero-budget-violation assertions.

- [ ] **Step 4: Run entire test suite**

Run: `.\.venv\Scripts\pytest -v`
Expected: All unit & perception tests PASS (and live Gold Benchmark passes once free API key is added to `.env`).

- [ ] **Step 5: Commit**

```powershell
git add tests/ src/cli.py
git commit -m "test(benchmark): add companion Pre-Qualifier PDF fixture and Pillar 1 Gold/Full benchmarks"
```
