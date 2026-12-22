# Pillar 1 Design Document (v2): Loop-Engineered & Tool-Calling Agentic Template Ingestion + AI Eval Suite

**Date:** 2026-12-22  
**Sandbox Location:** `D:\Jai\Projects\EKAMVISTAR\niriksha_agent_lab`  
**Target Integration:** `D:\Jai\Projects\EKAMVISTAR\EkamVistar_Niriksha\ai_service`  
**Approved Model Spec:** RunPod `muse-glimmer-1.5-30b` (Multimodal Vision + 262,144 Context + 32,768 Max Output + Concurrency = 3 + Configurable 300s Timeout — approved for both Sandbox and Production)

---

## 1. Intent & Why This Architecture Exists

Niriksha needs to ingest **any** accreditation manual/template PDF (NBA, NAAC, NIRF, etc.), extract **both** deep semantic requirements (what real-world evidence & key values are needed from a college's single source pool) **and** exact complex structures (borderless/merged/multi-page tables, 2D stacked fractions, dynamic meta-tables, clamps, step-brackets, and grounded pre-qualifier gates), and prove its reliability to humans with measurable evaluations.

With the upgraded **`muse-glimmer-1.5-30b` (Vision + 262K context + 32K output + 300s timeout)** spec, we no longer need cramped 8K micro-wires. We can implement **True Loop Engineering (`Act → Observe → Decide → Repeat`) with Autonomous Tool Selection**, paired with a **Lecture 17/18 Trace & Rubric Evaluation Pipeline**.

---

## 2. Our Professional Loop-Engineering Architecture ("Nested Dual-Loop")

Look at why naive agent designs fail at two extremes:
- **Extreme 1 (Rigid Pipeline):** Python hardcodes every step (`Step A -> Step B -> Step C`). Fails whenever a page layout, borderless table, or 2D fraction needs extra inspection.
- **Extreme 2 (Unguarded Free-For-All Agent):** One LLM is given tools and stops whenever *it thinks* it's done. Fails because LLMs often skip verification tools or grade their own incomplete output as "done."

**The Professional Solution — Nested Dual-Loop Engineering (`Inner Autonomous Tool Loop` + `Outer System Goal-Verification Loop`):**

```text
[Input: 1..N Official Framework PDFs]
        │
        ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│ AGENT 1: Global Document Scout                                               │
│ - Reads TOC, Criteria Summary (e.g., 1000 marks), Clocks (CAY/LYG/CFY),      │
│   and Reference Annexures (WK1-9, PO1-11, Allied Clusters)                   │
│ - Emits GlobalFrameworkContext + ordered multi-page SectionWindows           │
└──────────────────────────────────────────────────────────────────────────────┘
        │
        ▼  (Per SectionWindow — up to 3 sections concurrently via Semaphore(3))
┌──────────────────────────────────────────────────────────────────────────────┐
│ LOOP-ENGINEERED SECTION HARNESS (LangGraph Cyclic StateGraph)                │
│                                                                              │
│  ┌───► [1. ACT: Section ReAct Agent (muse-glimmer-1.5-30b Vision)] ◄──┐      │
│  │       • Analyses the section & autonomously selects tools:          │      │
│  │         - read_page_layout(page)         (text, bboxes, peek p±1)   │      │
│  │         - detect_tables_docling(page)    (ruled & borderless grids) │      │
│  │         - view_pdf_region_image(p, bbox) (2D fractions & headers!)  │      │
│  │         - test_formula_python(expr, ex)  (simpleeval on examples!)  │      │
│  │         - verify_verbatim_quote(p, txt)  (grounds eligibility rule) │      │
│  │         - lookup_global_context(kind)    (clocks, annexures, vars)  │      │
│  │         - submit_section_contract(...)   (proposes final contract)  │      │
│  │       • Every call logged by ToolTracker -> SectionExecutionTrace ──┘      │
│  │                           │ (on submit_section_contract)                   │
│  │                           ▼                                                │
│  │     [2. OBSERVE: Independent Goal Verification Harness]                    │
│  │       • Gate A (Deterministic Code): Schema valid, merged header widths,   │
│  │         no dummy doc_types, simpleeval AST + Worked-Example math pass,     │
│  │         verbatim quote match, no unextracted "Table No." captions.         │
│  │       • Gate B (Independent Multimodal Critic): Checks table/formula       │
│  │         fidelity & rubric completeness against page text + PNG crop.       │
│  │                           │                                                │
│  │                           ▼                                                │
│  │     [3. DECIDE: Did Work Meet the Goal?]                                   │
│  │       • Goal Met ──► Mark VERIFIED & Exit Loop!                            │
│  │       • Not Met (outer_round < 3) ──► Build structured ObservationFeedback │
│  └─────────(exact defect + suggested tool) & 4. REPEAT!                       │
│          • Circuit Breaker (round == 3 or tool_steps == 12) ──►               │
│            Save best state + trace & flag NEEDS_HUMAN_REVIEW                  │
└──────────────────────────────────────────────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│ STAGE 3: Cross-Section Variable Graph Linker & Bundle Persister              │
│ - Resolves variable exports -> imports (4A.N -> 4.6.1.FS, 5.1.S -> 5.2.RF,   │
│   5.1.DS -> 6.1.2.2.RDF), audits Marks Sum == 1000, handles incremental      │
│   companion Pre-Qualifier PDF attachment, saves to Sandbox Triple Store      │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Dual-Mode Tool Calling Safeguard
Some vLLM deployments on RunPod enable native OpenAI `tools=[...]` (`--enable-auto-tool-choice`), while others accept only `messages` + `response_format`. Our `RunPodVisionToolGateway` supports **Native OpenAI Tool Calling** with automatic transparent fallback to a **Structured ReAct JSON Action Envelope** (`{"thought", "action", "tool_name", "tool_args"}`), producing identical `ToolCallRecord` traces in both modes.

---

## 3. Core Contracts & Niriksha Integration

1. **`FrameworkBundleContract`:**
   - `GlobalFrameworkContext` (marks targets, `time_clocks`, `reference_dictionaries` from Annexures).
   - `List[SectionRequirementContract]` (Identity + `SemanticEvidenceSpec` for single-pool source matching + `FormOrTableBlueprints` covering all 5 universal archetypes & `MetaTableSpec` dynamic axes + `VariableAndMathContract` with `simpleeval` formulas & worked-example unit tests).
   - `EligibilityGateContract` (strictly grounded `EligibilityGateRule`s sharing the variable graph with SAR sections, supporting single-PDF, atomic multi-PDF, and incremental companion attachment).
   - `Dict[str, SectionExecutionTrace]` (`ToolTracker` logs: tools chosen, arguments, observations, outer-loop Critic feedback, retries, latency, tokens).
2. **Isolated Sandbox Triple Store & Drop-In Niriksha Adapter:**
   - Local JSON Vault + async SQLite (`SQLAlchemy 2.0`) + local-disk Qdrant (`QdrantClient(path=...)` with `BAAI/bge-base-en-v1.5` 768-dim vectors).
   - `niriksha_v2_adapter.py` converts deterministically to `TemplateFieldSchema` and `PreQualifierRuleSetSchema`.

---

## 4. Built-In AI Agent Evaluation & Human-Understanding Suite (Lectures 17 & 18)

To measure quality objectively and make agent behavior effortless for humans (you and your senior) to inspect, Pillar 1 ships with `src/evals/`:

1. **4-Class Golden Dataset (`tests/fixtures/golden_dataset_nba.json`):**
   - **Normal:** Standard table & narrative sections (`1.2.2`, `4.1`).
   - **Edge Cases:** Borderless tables (`Page 6 Table A9` = 14 cols, `Page 29 Table 5A` = 15 cols), 2D visual stacked fraction (`Page 35 Sec 5.3` + `Case 1 & 2`), official NBA typo (`Sec 1.2.3` printing `Table 1.3.3.1`), dynamic meta-tables (`Sec 9.8.1` `CFYm1..3`, `Sec 1.5.1` `PSO` cols), floor override (`Sec 4.6.1` `FS = max(FS, N+N2)`), subtle symbol scope (`RF` vs `RDF`), and table-free deep narrative (`Sec 2.2` Capstone).
   - **Out-of-Scope:** Reference Annexures (`WK1–9`, `PO1–11`, `Allied Clusters`) & Worked Example tables (`Example for Table 4A`) — must *not* become fillable fields.
   - **Adversarial / Traps:** Zero hallucinated external Pre-Qualifier rules (`Ph.D. >= 20%`) when given *only* the 62-page SAR PDF; conflicting multi-PDF thresholds flagged `NEEDS_HUMAN_REVIEW`.
2. **Priority-1 Deterministic Code Evaluation (`deterministic_checks.py`):**
   - Verifies schema validity, exact leaf-column counts, marks sum `== 1000`, `simpleeval` formula compilation & worked-example execution, verbatim quote grounding, **and Trace/Tool verification** (checking `SectionExecutionTrace` to confirm the agent invoked expected tools like `view_pdf_region_image` and `test_formula_python` on `Sec 5.3`!).
3. **Priority-2 LLM-as-a-Judge (`llm_judge.py` — `1–5` Rubrics, Higher = Better):**
   - Evaluates qualitative semantic understanding using explicit `1–5` rubrics across **5 metrics**:
     `relevance`, `correctness`, `faithfulness`, `helpfulness` (*actionability for humans & Pillar 2 single-pool matching*), and `hallucination_free`.
   - **Final Verdict Formula:** `final_pass = deterministic_pass and all(score >= 4 for score in judge_scores)`.
4. **Human-Understandable Visual Scorecard & Loop Replay (`html_scorecard.html`):**
   - Plain-English section summaries, `1–5` metric bars with Judge explanations, **step-by-step visual replay of the `Act → Observe → Decide → Repeat` tool & self-healing trace**, and **Pairwise Old-Niriksha vs. New-Agent comparison**.


---

## 5. Exact LLM Call Map (Zero Hidden Calls)

To keep latency predictable, debuggable, and cost-efficient on RunPod `muse-glimmer-1.5-30b`:

| Pipeline Step | Uses LLM? | Exact Call Trigger & Count | Why |
| :--- | :--- | :--- | :--- |
| **Stage 0: Perception (`PyMuPDF` + `Docling`)** | **NO (`0` calls)** | Pure local Python | Extracts text coordinates, table grids, and crops PNGs deterministically. |
| **Stage 1: Global Document Scout** | **YES (`1–2` calls / PDF)** | Once on TOC/Summary + Annexure headers | Extracts `time_clocks` (`CAY/LYG/CFY`), `total_marks_target`, and reference glossary rules; Python slices section boundaries. |
| **Stage 2A: Inner Section ReAct Agent (`ACT`)** | **YES (`1` call simple; `2–4` calls complex)** | Section text is pre-attached on Turn 1. Simple narrative sections submit in `1` call; complex table/math sections call `view_pdf_region_image` / `detect_tables_docling` / `test_formula_python` before submitting. | Avoids wasted round-trips on simple text sections while giving full visual + Python math verification on hard sections. |
| **Stage 2B: Outer Goal Verification (`OBSERVE`)** | **Gate A: `0` calls**<br>**Gate B: `0–1` call** | Gate A runs deterministic Python checks first (schema, header widths, `simpleeval` worked-example math, quote match, render-back column x-alignment). Gate B (Multimodal Critic LLM call) runs **only** on sections with complex tables, formulas, or warnings. | Saves ~50% of LLM calls by never running an LLM Critic on trivial 5-mark narrative prompts that pass all Python checks. |
| **Stage 2C: Outer Retry (`REPEAT`)** | **Conditional (`+1–2` calls)** | Only when Gate A or Gate B catches a concrete defect (`max_outer_rounds = 3`). | ~85% of sections pass Round 1; retries fire only where self-healing is genuinely needed. |
| **Stage 3: Variable Graph Linker, Triple Store & Niriksha Adapter** | **NO (`0` calls)** | Pure Python + local `fastembed` (`BAAI/bge-base-en-v1.5`) | Links `exports -> imports` (`RF` vs `RDF`), checks marks sum `== 1000`, and persists cleanly. |
| **Stage 4: AI Eval Judge (`llm_judge.py`)** | **Optional (`1` call / Golden case)** | Only when running `Eval Suite` (never during normal upload) | Grades 5 semantic rubrics (`1–5`) against the Golden Dataset. |

---

## 6. Sandbox Document Gateway Studio UI (`http://localhost:8090`)

Modeled after Niriksha's `DocumentGatewayStudio.tsx` & `DraftReviewInspector.tsx`, served directly by a lightweight FastAPI app (`src/api.py` + `src/ui/gateway_studio.html` — zero Node.js/Firebase setup):
1. **Upload & Scope Bar:** Upload Template PDF (+ optional Companion Pre-Qualifier PDF) and choose **"Quick Page Slice (e.g., Pages 6, 14, 35)"** for 15-second testing OR **"Full Document"**, with live SSE progress of active agent loops & LLM calls.
2. **Left Pane — Interactive PDF Page & Bounding-Box Viewer:** Crisp page image viewer (`< Prev | Page X / N | Next >`) that jumps to the selected section's page and highlights table/heading/formula bounding boxes.
3. **Right Pane — Section Tree & 4-Tab Inspector:**
   - **Tab 1 — Semantic Contract:** Plain-English intent, concrete single-pool files needed, mandatory rubric dimensions, time window, and exclusions.
   - **Tab 2 — Table Blueprint & Live Formula Tester:** True HTML merged-cell (`colspan`/`rowspan`) preview, dynamic meta-table badges (`PSO1..k`, `CFYm1..3`), variable imports/exports, and interactive inputs to test the extracted `simpleeval` formula live + Worked-Example unit test badge.
   - **Tab 3 — Agent Loop & Tool Trace (`Act → Observe → Decide → Repeat`):** Transparent step-by-step log of every LLM call, tool chosen, image crop inspected, Critic feedback, and latency.
   - **Tab 4 — Human Override & "Save to Golden Eval":** Edit any field/column/formula if needed and promote verified sections into `golden_dataset.json` with 1 click, or trigger the 5-Rubric LLM Judge Scorecard.
