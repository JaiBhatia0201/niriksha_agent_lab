# 04 — Agent Loop, Tool Interfaces & API Design (LLD)

> **Audience:** AI / Agent Engineers, Backend Engineers  
> **Scope:** Nested `LangGraph` Dual-Loop (`Act -> Observe -> Decide -> Repeat`), Pillar 1/2/3 autonomous tool catalogs, Critic gates, incremental `file_sha256` invalidation, FastAPI endpoints, and Studio UI Tabs 1–3.

---

## 1. The Nested Dual-Loop Pattern (Shared Across All 3 Pillars)

Every non-trivial agent task runs inside a bounded two-level loop compiled in **LangGraph** (`StateGraph`):
- **Inner Loop (`ACT`):** The LLM (`muse-glimmer-1.5-30b`) autonomously selects from a typed tool workbench, inspects real evidence (sheets, PDF crops, Python outputs), and submits a structured candidate artifact. Duplicate identical tool calls are blocked automatically; every tool invocation is recorded in `ToolTracker` for Lecture 18 trace auditing.
- **Outer Loop (`OBSERVE -> DECIDE -> REPEAT`):** Runs **Priority-1 Deterministic Python Invariants** first (fast, zero LLM tokens). Only if deterministic gates pass on complex items does it invoke **Priority-2 Multimodal / Faithfulness Critic**. If any gate fails, structured error feedback + `suggested_next_tools` loop back into `ACT` (max `3` rounds), always preserving the highest-scoring round so timeouts never wipe out prior good work.

```mermaid
stateDiagram-v2
    [*] --> CheckCheckpoint
    CheckCheckpoint --> Done: Valid SHA-256 + Schema Checkpoint Hit
    CheckCheckpoint --> Act: Cache Miss / File Updated

    state Act {
        [*] --> SelectTool
        SelectTool --> ExecuteTool: Autonomous Tool Call\n(ToolTracker logs args + result)
        ExecuteTool --> SelectTool: More evidence needed\n(step < max_tool_steps)
        ExecuteTool --> SubmitCandidate: submit_* tool called
        SubmitCandidate --> [*]
    }

    Act --> Observe: Candidate Payload + Trace

    state Observe {
        [*] --> DetGate: Gate A - Deterministic Python Checks
        DetGate --> FailFeedback: Any invariant fails\n(skip LLM Critic to save tokens)
        DetGate --> LlmCritic: Gate A passes & complex item
        LlmCritic --> Pass: Critic approves
        LlmCritic --> FailFeedback: Critic finds defect
    }

    Observe --> Decide
    Decide --> Done: Passed -> VERIFIED / AUTO_CONFIRMED
    Decide --> Act: Failed & round < max_rounds\n(Inject targeted feedback -> Repeat)
    Decide --> HumanQueue: Failed & round == max_rounds\n(Preserve best round -> NEEDS_REVIEW)

    Done --> [*]
    HumanQueue --> [*]
```

---

## 2. Pillar 2 Autonomous Tool Workbench & Critic Sequence

When Pillar 2 processes a `(section_code, matched_sheets_and_docs)` unit, the agent receives the Pillar 1 `data_slots` and chooses from **7 scoped tools**:

| Tool Name | Purpose | Deterministic Safety Guard |
|---|---|---|
| `lookup_section_slots(section_code)` | Fetches Pillar 1 `data_slots`, `leaf_columns`, `exclusion_rules`, and `EngagementContext` clocks (`CAY/LYG/CFY`). | Read-only Postgres lookup. |
| `inspect_sheet_window(document_id, sheet, row_start, row_end)` | Views banner metadata, detected headers, sample rows, and captured hyperlinks from `source_records`. | Clamped max 40 rows per call to protect context window. |
| `view_pdf_page_image(document_id, page, bbox?)` | Returns PNG crop of scanned registers, stamped eligibility lists, or certificates for `muse-glimmer-1.5-30b` Vision. | Clamped DPI/resolution, cached by `file_sha256`. |
| `propose_column_mapping(document_id, sheet, mappings[])` | Proposes `{source_header -> target_slot_or_col, confidence, rationale}` and tests data-type castability on 100% of rows in Python. | Rejects silent type-cast losses (>5% unexpected `NaN`). |
| `run_pandas_extraction(document_id, sheet, plan_spec)` | Executes restricted Python/Pandas filtering, deduplication, entity normalization, caps, and counts over full sheet rows. | No filesystem/network/exec imports; returns exact row provenance IDs (`source_record_ids`). |
| `check_existing_facts_and_conflicts(section_code, dept, years)` | Checks existing `facts` & cross-section exclusions (e.g., Lab `7.1` vs `7.5`, Research vs Consultancy, File A vs File B). | Flags conflicts cleanly instead of silently overwriting. |
| `submit_extracted_facts(entities[], entity_tags[], facts[], narrative_chunks[])` | Commits candidate outputs to Gate A + Gate B Critic verification. | Pydantic schema validation + mandatory `source_record_ids` check. |

### Pillar 2 Tool & Critic Sequence Diagram

```mermaid
sequenceDiagram
    participant Graph as LangGraph Outer Loop
    participant Agent as Pillar 2 ReAct Agent (30B)
    participant Tools as Tool Workbench (Python/Pandas/Vision)
    participant Critic as Deterministic + Critic Harness
    participant DB as Bridge (Postgres + Qdrant)

    Graph->>Agent: Target section_code + matched sheets + EngagementContext
    Agent->>Tools: lookup_section_slots(section_code)
    Tools-->>Agent: data_slots + exclusion_rules + CAY/LYG/CFY map
    Agent->>Tools: inspect_sheet_window(doc_id, sheet, 1, 20)
    Tools-->>Agent: Banner meta + headers + 20 sample rows + hyperlinks
    Agent->>Tools: propose_column_mapping(doc_id, sheet, mappings)
    Tools-->>Agent: Type-cast validation OK (0 unexpected nulls, conf=0.93)
    Agent->>Tools: run_pandas_extraction(doc_id, sheet, filter/dedupe/count plan)
    Tools-->>Agent: Canonical entities + scalar facts + exact source_record_ids
    Agent->>Tools: check_existing_facts_and_conflicts(section_code, dept, years)
    Tools-->>Agent: 0 conflicts (or 1 conflict detected -> log Soft Gate)
    Agent->>Graph: submit_extracted_facts(candidate)

    Graph->>Critic: Gate A (Provenance, Exclusions, Row Conservation, Schema)
    alt Gate A or B Fails
        Critic-->>Graph: Structured errors + suggested_next_tools
        Graph->>Agent: Repeat (Round N+1 with targeted feedback)
    else All Gates Pass
        Critic-->>Graph: PASS (confidence >= 0.85 -> AUTO_CONFIRMED, else NEEDS_REVIEW)
        Graph->>DB: Persist entities, entity_tags, facts, conflicts, source_passages
    end
```

---

## 3. Pillar 2 Deterministic Critic Gates (Zero-LLM Priority-1 Checks)

Before any Pillar 2 candidate commits to the Bridge, Python verifies 5 hard invariants:
1. **Unbroken Provenance:** Every `entity` and `fact` must reference at least one real `source_record_id` in PostgreSQL (no ungrounded numbers).
2. **Row Conservation & Cast Integrity:** Pandas extraction reports `total_rows = included + excluded_by_rule + blank_rows`; any unexplained dropped rows fail Gate A.
3. **Exclusion Rule Compliance:** Verifies declared exclusions (e.g., supernumerary TFWS/J&K, internship offers, accepted-only papers, out-of-window years) were explicitly applied and logged.
4. **Cross-Section Exclusivity:** Checks mutual-exclusion pairs declared in Pillar 1 (e.g., Research vs. Consultancy projects, Lab `7.1` vs. `7.5`, Placement vs. Higher Studies vs. Entrepreneurship).
5. **Anti-Spam Taxonomy Guard (Stage 3):** Rejects `AI_INFERRED` SDG/PO tags that lack a concrete 1-line justification or tag >5 generic SDGs onto a single narrow activity without evidence.

---

## 4. Incremental Ingestion & Invalidation Flow (`Approach A`)

Re-uploading a corrected spreadsheet must never require re-running 200+ files:

```mermaid
flowchart TD
    UP["Faculty Uploads File\n(e.g. Faculty Details_v2.xlsx)"] --> HASH["Compute file_sha256"]
    HASH --> CHK{"Exact file_sha256\nalready in engagement?"}
    CHK -->|"Yes"| SKIP["Skip (Idempotent No-Op)\nReturn existing receipt"]
    CHK -->|"No"| REP{"Replaces prior version\nof same logical file?"}
    REP -->|"Yes"| DEL["Mark prior source_document SUPERSEDED\nDelete old source_records, Qdrant passages,\nand downstream unconfirmed facts\n(Preserve human resolutions where keys still match)"]
    REP -->|"No"| NEW["Register new source_documents row"]
    DEL --> RUN["Run Stages 0 -> 4 ONLY for\nsections touched by this file's sheets"]
    NEW --> RUN
    RUN --> RECALC["Re-run Python formulas & conflict checks\nfor affected sections only"]
```

---

## 5. Pillar 3 Tool & 4-Gate Faithfulness Critic (Preview)

Pillar 3 uses the exact same Dual-Loop harness with 4 deterministic + LLM Critic gates:
1. **Number Lineage Gate (Python):** Regex-extracts every numeric literal in drafted prose and checks it against `facts`, `computed_values`, or `entities` rollups — blocks invented statistics.
2. **Citation Verification Gate (Python):** Every `[Source: file, sheet/page, rows]` citation must resolve to a real `source_record_id` in the section's evidence bundle.
3. **Example Leak Guard (Python):** Blocks placeholder values from Pillar 1's `reference_examples` (e.g., NBA's sample `2,357` students) from ever appearing in an institute's draft.
4. **Rubric & Faithfulness Critic (LLM):** Confirms all `mandatory_dimensions` are covered, official Annexure definitions (`context.reference_blocks`) are respected, and empty `data_slots` are marked honestly as `[MISSING EVIDENCE: ...]`.

---

## 6. FastAPI Endpoints & Studio UI Architecture (`http://127.0.0.1:8090`)

The single-page Document Gateway Studio expands cleanly into **3 tabs** backed by FastAPI + live `[INGEST]` / `[SOURCE]` / `[DRAFT]` terminal logs (`print(..., flush=True)`):

| Studio Tab | Pillar | Key Endpoints | User Capabilities |
|---|---|---|---|
| **Tab 1: Template Gateway** *(Implemented)* | Pillar 1 | `POST /api/bundles/ingest`, `GET /api/bundles`, `POST /api/bundles/{fw}/eval`, `POST /api/admin/clear-db`, `GET /api/bundles/{fw}/slots` *(new)* | Upload Template PDF, inspect split-pane PDF + bboxes, inspect `data_slots` & formulas, run Golden Eval Scorecard, clear sandbox DB. |
| **Tab 2: Source Pool & Review** *(Target)* | Pillar 2 | `POST /api/engagements`, `POST /api/engagements/{id}/sources/upload`, `GET /api/engagements/{id}/review-queue`, `POST /api/engagements/{id}/review/{item_id}/resolve`, `GET /api/engagements/{id}/taxonomy/{taxonomy}/matrix` | Configure `CAY/LYG/CFY` & department, upload messy Excels/PDFs, view per-sheet routing, inspect `entities` + `facts`, 1-click resolve Option-A Review Queue (low-conf maps, conflicts, missing proofs, `AI_INFERRED` SDG/PO tags), preview live 17-SDG / PO–PSO matrix. |
| **Tab 3: Draft Studio** *(Target)* | Pillar 3 | `GET /api/engagements/{id}/readiness`, `POST /api/engagements/{id}/draft/{section_code}`, `POST /api/engagements/{id}/eval` | View Pre-Draft Readiness & Gap Matrix, generate section drafts with inline clickable citations, inspect 4-Gate Critic trace & Lecture 17/18 Eval Scorecard, export print-clean tables. |
