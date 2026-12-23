# 05 — Pillars 2, 3 & Shared Bridge Architecture Handoff

> **Purpose:** Onboarding & alignment reference for teammates joining the **Niriksha Agent Lab** (`niriksha_agent_lab`) work on **Pillar 2 (Source Ingestion)**, **Pillar 3 (Draft Generation)**, and the **Shared Bridge Contract** connecting all three pillars.
> **Date:** 2026-12-23  
> **Runtime Model:** RunPod `muse-glimmer-1.5-30b` (Vision, 262K context, 32K max output, 300s timeout, concurrency = 3)  
> **Embedding Model:** `BAAI/bge-base-en-v1.5` (768-dim Cosine via `fastembed` — **must stay identical across all pillars**)  
> **Sandbox Isolation:** Isolated Postgres DB (`agent_lab_db` on port `5433`) and isolated Qdrant collections (`agent_lab_template_vectors`, `agent_lab_prequal_vectors` on port `6333`). Production `EkamVistar_Niriksha` code, DBs, and collections are untouched.

---

## 1. Core Design Philosophy (Framework-Agnostic & Loop-Engineered)

1. **Zero Framework Hardcoding:** NBA GAPC V4.0 is our first real test PDF, but every design decision must work equally well for **NAAC, NIRF, ABET, or any accreditation framework** without framework-specific patches.
2. **Loop Engineering (`Act → Observe → Decide → Repeat`):** Every pillar uses autonomous tool-selecting agents paired with deterministic Python + Multimodal Critics — never a blind one-shot LLM call.
3. **Python Does All Math, LLMs Do Semantic Understanding:** Counting rows, computing formulas (`SFR`, `FQI`, `RF`, `RDF`), and building the Criterion 2 **17 UN SDGs × Factors** matrix happen in deterministic Python/Pandas, never LLM mental math.
4. **Build Order Decision:**
   - **Step 1 (Current):** Lock the **Shared Bridge Contract** across Pillar 1 → Pillar 2 → Pillar 3 so all three speak one data language.
   - **Step 2:** Deep-dive design & build **Pillar 2 (Source Pool & Fact Ledger)** + add a **2nd UI tab** in the Document Gateway Studio (`http://127.0.0.1:8090`).
   - **Step 3:** Deep-dive design & build **Pillar 3 (Verified Draft Generation)** + add a **3rd UI tab** ("Draft Studio").

---

## 2. Why Original Niriksha "Felt Off" (Code Audit Findings)

Before designing the Bridge, we audited original `EkamVistar_Niriksha/ai_service/app/`:
- `pipelines/langgraph_source.py` (1,147 lines) extracted raw, unmapped `structured_data: dict` blobs without knowing Pillar 1's exact columns, formulas, or exclusion rules.
- `services/source_affinity.py` (1,217 lines) tried to guess criterion routing using brittle word-weight heuristics and capped Qdrant semantic similarity at `0.10`.
- Because messy, unverified data crossed into drafting, `pipelines/audit_generator.py` grew to **3,669 lines** bolted onto **15 separate patch modules** (`column_gate.py`, `column_map_store.py`, `matrix_pivot.py`, `table_binding.py`, `table_column_resolver.py`, `booklet_cards.py`, `grounding_guard.py`, `narrative_reconciler.py`, etc.) trying to clean up data *at draft time*.

**Takeaway:** The missing piece was a **strict, verified Bridge Contract** so nothing raw or unverified ever reaches Pillar 3.

---

## 3. What Pillar 1 Already Provides to the Bridge (Including Latest Upgrades)

Pillar 1 (`Template & Pre-Qualifier Ingestion`) was upgraded to be framework-agnostic and ready for Pillars 2 & 3:

| Pillar 1 Output | Storage | How Pillar 2 Uses It | How Pillar 3 Uses It |
|---|---|---|---|
| **Qdrant Template Vectors** (`BAAI/bge-base-en-v1.5`, 768-dim) | `agent_lab_template_vectors` & `agent_lab_prequal_vectors` | Routes messy college uploads to matching `(framework_code, section_code)` by meaning (even when filenames/terms differ) | Retrieves section-aligned evidence |
| **`semantic_evidence`** (`expected_evidence_artifacts`, `mandatory_dimensions`, `required_time_window`, `scope_and_exclusion_rules`) | Postgres `sandbox_template_sections` + Vault JSON | Tells Source Agent *what facts & years to extract*, what rules to enforce (e.g., exclusions), and what gaps to flag | Acts as the rubric checklist so the Draft Agent covers every required point |
| **`scope`** (`INSTITUTION` / `DEPARTMENT` / `PROGRAM` / `ALLIED_CLUSTER`) | Postgres + Vault JSON | Stamps extracted facts with the right org/RBAC level | Rolls up data at the exact scope required |
| **`tables`** (`header_rows`, typed `leaf_columns`, `archetype`, `meta_table`) | Postgres + Vault JSON | Maps Excel/PDF source columns directly into target `leaf_columns` | Renders exact tables with zero column drift |
| **`math`** (`exports_variables`, `imports_variables`, executable `formulas`, `worked_example_tests`) | Postgres + Vault JSON | Identifies cross-section variables (`S`, `DS`, `RF`, `RDF`, `AF1..AF3`) to compute | Executes formulas in Python `simpleeval` in topological dependency order |
| **`context.reference_blocks`** *(Back-matter Annexures, Glossaries, Allied Clusters)* | Vault JSON | Helps resolve Allied Department Clusters & official definitions | Prevents outdated definitions (e.g., uses official GAPC V4.0 POs from Annexure II & WK1–WK9 from Annexure I) |
| **`reference_examples`** *(Sample filled tables/rows from manual, kept strictly separate from fillable `tables`)* | Vault JSON | Helps disambiguate expected row grain & units | Acts as a **FORMAT REFERENCE ONLY** blueprint (Critic blocks copying example placeholder numbers!) |
| **`eligibility.rules`** | Postgres + Qdrant | Checks if pre-qualifier evidence exists | Auto-computes Pass/Fail Pre-Qualifier status |

*(Recent Pillar 1 reliability fixes also applied: multi-formula worked-example matching, best-round retention, Criterion intro tables like `4A/4B/4C` & `5A`, `Declaration` form capture, bogus section-code guards, multiline marks extraction, parent-container table deduplication, `Clear DB` Studio UI button, and live `[INGEST]` terminal progress logging.)*

---

## 4. The Shared Bridge Contract ("Verified Truth & Honesty Layer")

**Goal:** Connect Pillar 1 (Templates), Pillar 2 (Sources), and Pillar 3 (Drafts) so every piece of data crossing into drafting carries **Contract Binding, Proof/Provenance, Scope/RBAC, Time-Clock Alignment, Conflicts, and Gaps**.

```text
  PILLAR 1 (Template)                         THE SHARED BRIDGE                          PILLAR 3 (Draft)
  ───────────────────                         ─────────────────                          ────────────────
  SectionRequirementContract     ───────►  ┌───────────────────────────────────┐
  • leaf_columns, formulas                 │  A. EngagementContext             │
  • exports/imports variables              │     (CAY=2024-25, LYG, CFY,       │
  • mandatory_dimensions                   │      org/dept/program, RBAC role) │
  • reference_blocks & examples            ├───────────────────────────────────┤
  • BAAI Qdrant vectors                    │  B. EvidenceFactLedger (Postgres) │ ──────► Deterministic Tables
                                           │     • Bound Table Rows (mapped    │         + Python Formulas
  PILLAR 2 (Source Pool)                   │       to exact Pillar 1 columns)  │         (0 LLM math!)
  ──────────────────────                   │     • Exported Variables (S, DS,  │
  Reads A + Pillar 1 Contract    ───────►  │       RF, RDF, 17-SDG Matrix)     │
  Extracts & computes via Python           │     • Exact Provenance Pointers   │
                                           │       (file, sheet/page, rows)    │
                                           ├───────────────────────────────────┤
                                           │  C. EvidenceNarrativePool (Qdrant)│ ──────► Grounded Prose
                                           │     • BAAI vectors + RBAC filters │         with inline
                                           │       (dept_id, section_codes)    │         [Source] citations
                                           ├───────────────────────────────────┤
                                           │  D. Readiness & Anomaly Ledger    │ ──────► Honest [MISSING]
                                           │     • Conflicts (File A vs B)     │         tags & Pre-Draft
                                           │     • Missing Artifacts per sec   │         Readiness Score
                                           │     • Cross-criterion summaries   │
                                           └───────────────────────────────────┘
```

### Three Non-Negotiable Bridge Rules
1. **Shared Embedding Space:** All Qdrant collections across Pillars 1 & 2 use **`BAAI/bge-base-en-v1.5`** (768-dim Cosine).
2. **Canonical Join Keys:** Everything joins cleanly on **`(framework_code, section_code)`** (plus **`table_id`** for tabular rows and **`engagement_id`** for institute runs).
3. **RBAC + Cross-Criterion Safety:** Every fact row and Qdrant chunk carries `org_id`, `department_id`, `program_id`, and `visibility_scope`. Cross-criterion references (e.g., `5.1 → 5.3` or `2.3 → 4.1`) read verified summaries/variables from the Bridge without leaking restricted raw files across departments.

---

## 5. Pillar 2 Overview — Single-Pool Source Ingestion Agent

1. **Stage 0 — Deterministic Multi-Format Perception (0 LLM calls):**
   - **Excel/CSV (`openpyxl`/`pandas`):** Preserves every sheet, header row, exact cell values, formulas, and row numbers (never destroys tables by naive text chunking).
   - **PDF/Scans (`PyMuPDF` + `Docling` + Vision PNG cropper):** Reuses Pillar 1's cached perception for scanned certificates, signed letters, and tables.
   - **DOCX (`python-docx`) & Images (Vision on `muse-glimmer-1.5-30b`).**
   - Every upload is stamped with RBAC metadata + `file_sha256`.
2. **Stage 1 — Semantic File-to-Section Router:**
   - Profiles each file/sheet (headers, sheet names, sample rows) → embeds with `BAAI/bge-base-en-v1.5` → queries Pillar 1's `agent_lab_template_vectors`.
   - **One file can feed multiple sections** (e.g., `Capstone_Projects.xlsx` feeds `2.2`, `2.7`, and `3.5`).
3. **Stage 2 — Dual-Loop Autonomous Fact Agent (`Act → Observe → Decide → Repeat`):**
   - Autonomous tools: `lookup_template_contract`, `run_pandas_code` (deterministic counts, deduplication, and **Criterion 2's 17 UN SDGs × Factors percentage matrix**), `view_pdf_page_image`, and `check_fact_conflicts`.
   - **Critic Gate:** Rejects any fact lacking a **Source Provenance Pointer** (`file`, `sheet/page`, `row_range` or verbatim quote) or violating a Pillar 1 exclusion rule.
4. **Storage:** Verified rows/variables/matrices in Postgres (`EvidenceFactLedger`); RBAC-filtered narrative excerpts in Qdrant (`agent_lab_source_chunks`).

---

## 6. Pillar 3 Overview — Verified Draft Generation Agent

1. **Stage 1 — Topological Dependency Planner:** Drafts sections in variable dependency order (`Part A` → `5.1` → `5.2`/`5.3` → `6.1.2.2`) using Pillar 1's variable graph and the Bridge's cross-criterion bus.
2. **Stage 2 — Deterministic Tables, Python Math & Gap Report (0 LLM calls):**
   - Populates tables directly from `EvidenceFactLedger`.
   - Runs Pillar 1's compiled formulas in `simpleeval` Python sandbox.
   - Computes an explicit **Missing Evidence Checklist** before drafting prose.
3. **Stage 3 — Dual-Loop Narrative Writer + 4-Gate Critic (`Act → Observe → Decide → Repeat`):**
   - **Writer (`Act`):** Covers every `mandatory_dimensions` item grounded strictly in verified tables + RBAC-filtered Qdrant narrative chunks, with inline `[Source: file, p.X]` citations.
   - **Critic (`Observe → Decide`):** Enforces 4 hard gates:
     1. All `mandatory_dimensions` from Pillar 1 addressed.
     2. Every number in prose matches Python-computed tables/formulas.
     3. Every factual claim has a real Pillar 2 citation (and zero leaked numbers from `reference_examples`).
     4. Missing artifacts marked honestly as `[MISSING EVIDENCE: ...]` rather than fabricated.
   - **AI Evals (Lecture 17/18):** Evaluated via deterministic checks + 5-metric LLM-as-a-Judge (`relevance`, `correctness`, `faithfulness`, `helpfulness`, `hallucination_free`).

---

## 7. Open Decisions & Inputs Pending Before Pillar 2 Spec

1. **Conflict & Gap Gate Policy on the Bridge:** Decide between **Hard Gate** (block drafting until human resolves conflicts/gaps) vs **Soft Gate** (generate Draft-with-Flags + `[MISSING EVIDENCE]` markers so institutes can iterate section-by-section).
2. **Real Source Samples (Priya Ma'am):** Waiting on real Criterion 1, 2, 4, 5 Excel/PDF samples (especially Criterion 2 SDG sheets) + the Institute-vs-Department scope ground-truth sheet. *(We can build and test Pillar 2 with realistic synthetic Excels/PDFs first, then plug in real samples with zero redesign.)*
3. **Second Framework Validation:** Test a real **NAAC** template PDF through Pillar 1 once available to prove multi-framework generalization end-to-end.
