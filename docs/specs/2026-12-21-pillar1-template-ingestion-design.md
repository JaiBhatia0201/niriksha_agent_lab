# Pillar 1 Design Document: Unified Agentic Template & Pre-Qualifier Ingestion Engine (RunPod-8K-Safe)

**Date:** 2026-12-22  
**Sandbox Location:** `D:\Jai\Projects\EKAMVISTAR\niriksha_agent_lab`  
**Target Integration:** `D:\Jai\Projects\EKAMVISTAR\EkamVistar_Niriksha\ai_service` (Pillar 1 + Pre-Qualifier Template Pipeline)  
**Status:** Ready for Human Partner Review & Sign-Off

---

## 1. Intent & Why We Are Building This

Niriksha's goal is an end-to-end, framework-agnostic accreditation engine where:
1. Official template/manual PDFs for **any** framework (NBA, NAAC, NIRF, etc.) are ingested automatically and understood completely.
2. An institute dumps its raw documents/spreadsheets into **one single unstructured source pool**.
3. The system understands those sources and generates an accurate, audit-ready accreditation report + pre-qualifier eligibility check.

Today, Niriksha's template extraction is the upstream bottleneck causing downstream failures:
- **Lack of Semantic Understanding:** Base extraction slices headings and boxes geometrically, emitting placeholder requirements (`"sec_2_2_evidence"`) and skipping LLM analysis entirely on narrative-only sections (such as Criterion 2 and Sections 3.1–3.6 in NBA), forcing developers to maintain manual override files like `booklet_cards.json` and `nba.yaml`.
- **Complex & Borderless Table Failures:** PyMuPDF (`fitz.find_tables()`) misses unruled/borderless tables completely (e.g., `Table A9` on Page 6, 3 tables on Page 27, `Table 5A` on Page 29 of the 62-page NBA GAPC V4.0 SAR PDF). V2's complex structurer crops only a single page's tight bounding box (cutting off multi-page tables and external footnotes) and silently falls back to unverified raw parsing when its 1-shot 8B call fails.
- **Corrupted Formulas & Missing Non-Linear Rules:** Text-only extraction corrupts 2D stacked math fractions (e.g., Page 35 `AF1/RF1` loses its division bar in raw PDF text) and fails to capture clamps (`FS = max(FS, N + N2)`), caps, piecewise scoring tables, and cross-section variables (`S` vs `DS`, `RF` vs `RDF`).
- **Disconnected Pre-Qualifier Pipeline:** Original Niriksha built a separate regex/seed-based Pre-Qualifier extractor (`PreQualifierTemplatePipeline` + hardcoded `nba_ug.py` rules) that shares zero variable definitions with Part A or Criteria 4 & 5.

**Pillar 1 solves all four problems in one unified, self-verifying Agentic Ingestion Engine** — engineered from Day 1 to run reliably inside **RunPod `Qwen3-VL-8B`'s strict 8,192-token / 1,024-output-token ceiling**.

---

## 2. Hard Production Constraint: The "RunPod-8K-Safe" Design Law

In production `EkamVistar_Niriksha`, **only the company's self-hosted RunPod `Qwen/Qwen3-VL-8B-Instruct` gateway is approved for use** (no production Gemini dependency assumed). That imposes four non-negotiable physics rules that our sandbox **must simulate and enforce from Day 1**:

1. **Total Context Window `<= 8,192` tokens (`input + output`):** Every single LLM call in our sandbox is enforced by a `RunPodBudgetGuard` to keep `input_tokens <= 5,500` and `max_output_tokens <= 900` (comfortably below RunPod's `1,024` output cap so JSON **never** truncates mid-object).
2. **At Most 1 Targeted Cropped Image per Vision Call (`<= 1024px` max edge):** Never dump 3 full-page PNGs into one call. Python crops and downscales **only the exact table header/footer or formula region needed**, keeping image tokens around `500–1,100` tokens.
3. **Explicit LangGraph State Routing (No Reliance on Native Multi-Tool Function Calling):** Instead of expecting an 8B vLLM endpoint to juggle OpenAI `tools=[...]` + strict `json_schema` simultaneously, agents emit tiny, flat, compact Pydantic JSON objects (including simple boolean/enum action flags like `"needs_next_page_stitch": true`), and **LangGraph Python edges execute the tools deterministically**.
4. **Concurrency `<= 2` (`asyncio.Semaphore(2)`):** Matches Niriksha's RunPod GPU queue limit.

*(Bonus: If management ever approves a larger model like Gemini 2.5 later, flipping `STRICT_8K_PROFILE=false` in config works out of the box without changing a single contract.)*

---

## 3. Goals, Non-Goals & Anti-Goals

### Goals
1. **Framework-Agnostic Ingestion (Zero Hardcoded Framework YAML/Cards):** Work across NBA, NAAC, NIRF, and future frameworks without `booklet_cards.json` or hardcoded regex rule packs.
2. **Unified Bundle Support (Atomic OR Incremental Attachment):** Accept a **single template PDF** (e.g., 62-page NBA SAR PDF alone), an **atomic multi-PDF bundle** (`ingest([sar.pdf, pre_qualifier.pdf])`), OR **incremental companion attachment** (`attach_companion_pdf(bundle_id, pre_qualifier.pdf)`). Conflicting rules across two PDFs never silently overwrite — Stage 5 records both verbatim quotes and marks `NEEDS_HUMAN_REVIEW`. Produces two linked contracts sharing one variable graph:
   - `TemplateRequirementContract` (Part A profile + Criteria/Metrics + Reference Annexures)
   - `EligibilityGateContract` (Pre-Qualifier / IIQA pass-fail gate rules)
3. **Deep Semantic + Structural Extraction:** For every section, capture **both** *what real-world evidence & key values are required from a single source pool* (even for table-free narrative sections) **and** *exact complex table blueprints + executable calculation rules*.
4. **Self-Healing Micro-Turn Verification (`Builder <-> Critic` Loops):** Repair borderless tables, multi-tier merged headers, multi-page split tables, dynamic meta-tables, and 2D visual fractions within `max_attempts = 3`, using the PDF's own worked example tables/cases as automated unit tests whenever present.
5. **Drop-In Niriksha Compatibility:** Emit clean Pydantic contracts with deterministic adapters back to Niriksha's Triple Store.

### Non-Goals (For Pillar 1)
- Ingesting or matching institute evidence files from the single source pool (**Pillar 2**).
- Generating prose SAR drafts or scoring an institute's pre-qualifier (**Pillar 3**).
- Building a frontend React/Next.js UI in the sandbox (CLI runner + HTML Visual Audit Report only).

### Anti-Goals (Failure Even If Code Runs)
- **Exceeding RunPod's 8K / 1,024-Token Envelope:** Any prompt or schema that requires `> 1,024` output tokens in one turn is an automatic design defect.
- **Ungrounded Rule Invention:** Never hallucinate eligibility gates or formulas from training memory if not printed in the uploaded PDF(s).
- **Silent Fallbacks:** Never swallow verification failures and mark a broken table `"OK"`.
- **LLM Mental Math:** Formulas must compile to deterministic `simpleeval` AST expressions.
- **Touching Company RunPod or Main Niriksha DBs from Sandbox:** Strictly prohibited.

---

## 4. Sandbox Stack & Free RunPod-Equivalent Models (Architect Calls)

| Concern | Sandbox Choice (Architect Call) | Migration Path Back to `EkamVistar_Niriksha` |
| :--- | :--- | :--- |
| **Language & Runtime** | Python 3.11+ in isolated `.venv` inside `niriksha_agent_lab` | Same Python runtime as `ai_service` |
| **PDF Layout & Geometry** | **`PyMuPDF` (`pymupdf`) + `Docling` (IBM TableFormer/Layout)** cached on disk by `(pdf_sha256, page)` | Add `docling` to `ai_service/requirements.txt` |
| **Agent Orchestration** | **`LangGraph`** (`StateGraph` with micro-turn nodes, bounded retry edges & per-section disk checkpoints) | Already installed in `ai_service` |
| **Sandbox Free VLM/LLM** | OpenAI-compatible `SandboxLLMGateway` enforcing **`RunPodBudgetGuard` (`<= 5,500` in / `<= 900` out / `1` image / `Semaphore(2)`)**, backed by free API keys in `.env`:<br>- **Primary Free Multimodal:** Google AI Studio Free **`gemini-2.5-flash`** (via OpenAI-compatible `/v1beta/openai/chat/completions`) OR **OpenRouter Free Qwen-VL** (`qwen/qwen2.5-vl-32b-instruct:free` / `72b:free`)<br>- **Optional Text/Vision Fast:** **Groq Free** (`meta-llama/llama-4-scout-17b-16e-instruct`) or local **Ollama** (`qwen2.5vl:7b`) | Swap 1 adapter class to `DualLLMGateway.call_runpod_qwen` — zero prompt resizing needed because every call already respects `8K / 900 out`! |
| **Safe Math Compiler** | **`simpleeval`** (restricted AST evaluator supporting `min`, `max`, `round`, `sum`, `avg`, piecewise conditionals) | Stage 4 upgrades Niriksha's `pre_qualifier_math.py` (`safe_eval_formula`) to `simpleeval` |
| **Sandbox Triple Store** | 1. JSON files in `sandbox_data/vault/`<br>2. **SQLite** (`sandbox_data/sandbox.db`) via **SQLAlchemy 2.0 async**<br>3. **Qdrant Local Disk Mode** (`QdrantClient(path="sandbox_data/qdrant_local")`) + **`BAAI/bge-base-en-v1.5` (768-dim)** via `fastembed` | Swap SQLAlchemy URL to Postgres and `QdrantClient(path=...)` to `QdrantClient(url=...)` |

---

## 5. Approaches Considered

1. **Approach A — Unified Document Intelligence Engine, Dual Linked Contracts *(Chosen by Human Partner)*:**
   - One micro-turn agentic engine accepts `1..N` official PDFs for a framework version, builds a shared Cross-Section Variable Graph, and outputs both `TemplateRequirementContract` and `EligibilityGateContract`.
2. **Approach B — Separate SAR Template Pipeline & Pre-Qualifier Pipeline *(Rejected)*:**
   - Rejected because it duplicates PDF/formula agent logic and disconnects shared variables (`SFR`, `Intake`, `Cadre`, `Approvals`) between Pre-Qualifier and SAR sections.

---

## 6. Pillar 1 Micro-Turn Agentic Architecture (Engineered for an 8B VLM)

Why did Niriksha's 1-shot 8B calls fail before? Because an 8B model drops details when asked to extract a 15-column table, semantic requirements, and formulas **all in one JSON response**.  
When decomposed into **focused micro-turns (`<= 750` output tokens each)** with **deterministic Python + targeted visual Critic loops**, an 8B VLM becomes remarkably reliable:

```text
[Input: 1..N Official Framework PDFs]
        │
        ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│ STAGE 0: Deterministic Hybrid Perception & Page Cache (Zero LLM Tokens)      │
│ - PyMuPDF: Words + [x0, y0, x1, y1], captions ("Table No..."), equation      │
│   regions, and on-demand cropped PNG renderer (clamped <= 1024px edge)       │
│ - Docling: Detects ruled AND borderless table bounding boxes + cell grids    │
│   (catches Page 6 Table A9, Page 27 tables, Page 29 Table 5A!)               │
└──────────────────────────────────────────────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│ MICRO-AGENT 1: Document Scout (Chunked Front/TOC + Back/Annexure Scan)       │
│ - Reads TOC & Summary pages in <=4K chunks -> Global marks target (e.g. 1000)│
│ - Extracts Time-Clock legends (CAY/LYG/CFY) & Reference Annexures (WK/PO)    │
│ - Builds ordered Section Windows + classifies Worked-Example blocks          │
└──────────────────────────────────────────────────────────────────────────────┘
        │
        ▼  (Per Section Window — Persisted to Disk Checkpoint After Each Section)
┌──────────────────────────────────────────────────────────────────────────────┐
│ SECTION LANGGRAPH SUBGRAPH (Each turn <= 4.5K total tokens, <= 850 out)      │
│                                                                              │
│  [Turn 2A: Table Header & Archetype Builder] (1 table crop PNG + Docling)    │
│     ├─► Emits compact header_tree, archetype, dynamic_axes (< 550 tokens)    │
│     ├─► If boundary crosses page bottom -> deterministic stitch crop of p+1  │
│     ▼                                                                        │
│  [Turn 2B: Table Critic] (Python column/span check + 1-crop visual check)    │
│     └─► Defect & attempt < 3? ──► Loop back to Turn 2A with 2-line fix note  │
│     │                                                                        │
│     ▼ (Runs on EVERY fillable section, even table-free narrative sections!)  │
│  [Turn 3A: Semantic Evidence Builder] (Text-only, ~1.2K in / ~450 out)       │
│     └─► Emits intent, real expected source artifacts, rubric checklist,      │
│         entity_grain, time_window, and anti-duplication/exclusion rules      │
│     │                                                                        │
│     ▼ (Runs when section/table contains math, %, ratios, brackets, symbols)  │
│  [Turn 3B: Visual Formula & Variable Compiler] (1 tight equation/table crop) │
│     ├─► Reads 2D visual fractions (Page 35 AF1/RF1!), clamps, caps, step-    │
│     │   brackets, exports_variables & imports_variables (< 500 tokens out)   │
│     ▼                                                                        │
│  [Turn 3C: Math & Worked-Example Critic]                                     │
│     ├─► Python AST/simpleeval compile + variable check                       │
│     ├─► Executes compiled formula against PDF's Worked Example numbers!      │
│     └─► Mismatch & attempt < 3? ──► Loop back to Turn 3B with exact math diff│
│     │                                                                        │
│     ▼ (Runs on Part A / Eligibility notes / Companion Pre-Qualifier pages)   │
│  [Turn 4: Grounded Eligibility Gate Extractor + Verbatim Quote Verifier]     │
│     └─► Python verifies verbatim quote exists on page; drops ungrounded!     │
└──────────────────────────────────────────────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│ STAGE 5: Deterministic Cross-Section Graph Linker & Global Audit             │
│ - Links variable exports -> imports (4A.N -> 4.6.1.FS, 5.1.S -> 5.2.RF,      │
│   5.1.DS -> 6.1.2.2.RDF) without needing a giant full-PDF prompt!            │
│ - Verifies Criterion Marks Sum == Global Summary Target (1000)               │
│ - Resolves caption typos (Table 1.3.3.1 inside Section 1.2.3)                │
│ - Commits to Sandbox Triple Store + outputs HTML Visual Audit Report         │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Why Compact Wire Schemas Make 8B Outputs Bulletproof
Following the best idea already hinted at in Niriksha (`CompactWire` models), LLMs never emit verbose boilerplate UUIDs, provenance dicts, or redundant flat lists:
- **LLM emits compact wire JSON (`<= 500–850` tokens)** → **Deterministic Python expands it** into the full `SectionRequirementContract`!
- For a 15-column table like `Table 5A` (Page 29), emitting 15 short column specs in compact form takes **~380 tokens** — well under RunPod's `1,024` cap.

---

## 7. Core Data Contracts (Framework-Agnostic Pydantic Schemas)

All assembled contracts live in `src/contracts/` (assembled by Python from the compact micro-turn outputs):

1. **`GlobalFrameworkContext`:**
   - `framework_code`, `hierarchy_levels`, `total_marks_target`, `unit_marks_targets`, `time_clocks` (`CAY`, `LYG`, `CFY`, or NAAC `Y1..Y5`), and `reference_dictionaries` (`WK1..WK9`, `PO1..PO11`, `Allied_Department_Clusters`).
2. **`SectionRequirementContract`:**
   - **Identity & Provenance:** `section_code`, `parent_code`, `title`, `scope` (`INSTITUTION` | `DEPARTMENT` | `PROGRAM` | `ALLIED_CLUSTER`), `marks`, `source_pages`, `printed_caption_note` (handles official typos like `Table 1.3.3.1` under `1.2.3`).
   - **`SemanticEvidenceSpec`:** `intent_summary`, `expected_evidence_artifacts` (real college files/sheets needed from the single pool), `mandatory_dimensions` (parenthetical rubric checklist), `entity_grain`, `required_time_window`, `scope_and_exclusion_rules`.
   - **`FormOrTableBlueprints`:** Supports all 5 universal archetypes (`repeating_entity_table`, `banded_repeating_table`, `repeating_with_formula_footer`, `fixed_variable_matrix`, `structured_form_fields`) + `MetaTableSpec` (`dynamic_columns_from`, `dynamic_row_groups_from`, `repeat_table_instances_for`) + multi-row `header_tree` & typed `leaf_columns`.
   - **`VariableAndMathContract`:** `exports_variables`, `imports_variables` (linked to `provider_section_code`), `formulas` (`simpleeval` AST-validated expressions + clamps/floors/caps/zero-outs + piecewise scoring brackets), and `worked_example_tests` (`inputs`, `expected`, `computed`, `passed`).
   - **Verification Metadata:** `verification_status` (`VERIFIED` | `NEEDS_HUMAN_REVIEW`), `attempts_used` (`1..3`), `unresolved_issues`.
3. **`EligibilityGateContract`:**
   - `rules: List[EligibilityGateRule]` with `rule_code`, `title`, `mandatory`, `linked_variables` (shared with `SectionRequirementContract`), `pass_expression` (`simpleeval`), `gap_expression`, `applicability_condition`, and mandatory `provenance` (`pdf_filename`, `page_number`, `verbatim_quote` verified in Python).
4. **Niriksha Compatibility Adapter (`src/adapters/niriksha_v2_adapter.py`):**
   - `to_niriksha_template_fields(bundle) -> List[TemplateFieldSchema]` (backward-compatible for existing Niriksha UI + stores `MetaTableSpec`, `SemanticEvidenceSpec`, and float marks in JSONB; eliminates `booklet_cards.json`).
   - `to_niriksha_pre_qualifier_pack(bundle) -> PreQualifierRuleSetSchema` (paired with a Stage 4 upgrade of Niriksha's `pre_qualifier_math.py` to `simpleeval`).

---

## 8. Sandbox Benchmark & Acceptance Criteria ("Definition of Done" for Pillar 1)

Split into a **Fast Gold-Slice Suite** (`tests/benchmark_pillar1_gold.py` — 10 hardest pages, runs in ~1–2 minutes) and a **Full Checkpointed Run** (`tests/benchmark_pillar1_full.py` — full 62-page NBA PDF with per-section disk resume, plus a 2-page companion Pre-Qualifier PDF fixture in `tests/fixtures/` on Day 1 and the colleague's NAAC PDF once added):

1. **8K / 900-Token Budget Compliance:** **100% of LLM calls** pass `RunPodBudgetGuard` (`input_tokens <= 5,500`, `output_tokens <= 900`, `images <= 1`).
2. **Global Completeness:** Extracts Part A (`1–13`), Part B Criteria `1–9` totaling `1000` marks, Part C, and Annexures `I–III` as reference blocks (zero worked-example tables leaked as fillable fields).
3. **Borderless & Multi-Tier Merged Tables:** Accurately reconstructs `Table A9` (Page 6, 14 leaf columns across 3 header tiers) and `Table 5A` (Page 29, 15 columns) despite `PyMuPDF` seeing `0` ruled tables.
4. **2D Visual Fractions & Worked-Example Proof:** Extracts Page 35 Section `5.3` Cadre formula with division bars (`AF1/RF1`, `AF2/RF2`, `AF3/RF3`), cap at `25`, zero-out guard, and passes `Case 1 (= 25)` & `Case 2 (= 32 -> 25)` in `simpleeval`.
5. **Non-Linear Clamps, Step-Rubrics & Variable Graph:** Captures `4.6.1` floor rule (`FS = max(FS, N + N2)`), `5.1` SFR step-brackets, and distinguishes `RF = S/20` (`5.2, 5.3, 5.5`) from `RDF = DS/20` (`6.1.2.2` Page 40).
6. **Dynamic Meta-Tables & Official Typos:** Captures `PSO` dynamic columns (`1.5.1`, `3.8.1`), `CFYm1..3` multiplied tables (`9.8.1`), and maps `Table 1.3.3.1` cleanly under Section `1.2.3`.
7. **Table-Free Semantic Checklists:** Extracts mandatory rubric dimensions and concrete expected evidence artifacts for narrative sections (`2.2` Capstone Projects, `3.3` Lab Assessment, `8.1` Continuous Improvement).
8. **Grounded Eligibility Gates:** Extracts strictly grounded gates from the 62-page PDF without inventing unlisted rules, and merges companion Pre-Qualifier PDF rules seamlessly (both atomic and incremental).

---

## 9. Left to the Builder
- Exact micro-turn prompt wording and compact JSON wire field aliases.
- Stage 0 disk cache layout (`sandbox_data/cache/`) for `PyMuPDF` + `Docling` + cropped PNGs.
- HTML styling of the Visual Audit Report (`sandbox_data/reports/`).
