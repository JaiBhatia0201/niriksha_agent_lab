# 01 — System Architecture

> **Audience:** Senior Engineering Leads, Architects, and Team Members  
> **Scope:** End-to-end architecture of the **Niriksha Agentic Accreditation Engine** (`Pillar 1`, `Shared Bridge`, `Pillar 2`, `Pillar 3`).

---

## 1. Executive Context & Why We Re-Architected

The original `EkamVistar_Niriksha` platform was built as an **AI-assisted linear pipeline**, not a truly agentic, contract-driven system. Forensic auditing of the legacy codebase revealed four structural bottlenecks:

1. **Weak Template Semantics (Pillar 1):** Legacy template extraction focused on regex/box geometry, missed borderless tables (e.g., NBA `Table A9`, `Table 5A`), emitted dummy evidence requirements (`sec_X_evidence`), and did not verify formulas against worked examples in the manual.
2. **Contract-Blind Source Extraction (Pillar 2):** `langgraph_source.py` (1,147 lines) extracted unmapped `structured_data` blobs without knowing what columns, units, or exclusions Pillar 1 required. `source_affinity.py` (1,217 lines) compensated with brittle keyword heuristics and capped Qdrant semantic matching at `0.10`.
3. **Draft-Time Patch Sprawl (Pillar 3):** Because raw, unverified data reached drafting, `audit_generator.py` grew to **3,669 lines** backed by 15 separate repair modules (`column_gate.py`, `column_map_store.py`, `source_schema_transformer.py`, `table_binding.py`, `grounding_guard.py`, etc.).
4. **Hardcoded Domain Rules:** Hardcoded 16-entry synonym lexicons and NBA-specific booklet cards made onboarding NAAC, NIRF, or revised NBA formats fragile and slow.

### Core Architectural Principles of the New Engine

| Principle | Engineering Rule |
|---|---|
| **Framework-Agnostic by Construction** | Zero NBA/NAAC/NIRF hardcoded business logic in Pillar 2 or Pillar 3. Pillar 1 compiles *any* accreditation PDF into typed `SectionRequirementContract` + `data_slots` that dynamically drive downstream agents. |
| **Loop Engineering (`Act -> Observe -> Decide -> Repeat`)** | Every complex extraction, mapping, and drafting step runs inside a bounded self-correcting loop with autonomous tool selection and deterministic + multimodal Critic gates. |
| **Separation of Truth vs. Search** | **PostgreSQL holds truth** (contracts, blanks, raw rows, canonical entities, verified facts, conflicts). **Qdrant is strictly for semantic search** (finding candidate sections and narrative passages). **Numbers are never read from Qdrant.** |
| **Python-Only Arithmetic** | LLMs never count rows, sum budgets, compute ratios, or calculate percentages in prose. All math runs in deterministic Python (`Pandas` and `simpleeval`). |
| **Explicit Honesty (Soft Gate)** | Missing proofs and cross-file contradictions are never silently guessed. They are persisted as first-class gaps/conflicts and surfaced cleanly in the UI and draft. |

---

## 2. End-to-End 3-Pillar + Bridge Architecture

```mermaid
flowchart TD
    subgraph IN["External Inputs"]
        PDF["Accreditation Manual PDF\n(NBA / NAAC / NIRF / Companion PQ)"]
        POOL["Institute Single Source Pool\n(.xlsx, .xls, .ods, .csv, .pdf,\nScans, .docx — 200+ messy files)"]
        CTX["Engagement Context\n(Org, Dept, Program, RBAC Role,\nCAY / LYG / CFY Clock Mapping)"]
    end

    subgraph P1["Pillar 1: Template & Pre-Qualifier Ingestion (Implemented v1 -> v1.1 Hardening)"]
        P1_S0["Stage 0: Perception Cache\n(PyMuPDF + Caption Regions + Docling + PNG Crops)"]
        P1_SC["Global Document Scout\n(Sections, Intro Tables, Annexures, Declaration)"]
        P1_LP["Dual-Loop Section Agent\n(7-Tool ReAct + Vision + Math Critic)"]
        P1_LK["Global Variable Linker &\ndata_slots Compiler"]
        P1_S0 --> P1_SC --> P1_LP --> P1_LK
    end

    subgraph BR["Shared Bridge: Verified Truth & Honesty Layer (Target Architecture)"]
        PG_T["Postgres: Template Truth\ntemplate_versions, template_sections,\ndata_slots, formulas, gate_rules"]
        QD_T["Qdrant: Template Search\nagent_lab_template_vectors\nagent_lab_prequal_vectors\n(BAAI/bge-base-en-v1.5, 768d)"]
        PG_S["Postgres: Evidence Truth\nsource_documents, source_records,\ncolumn_mappings, entities, entity_tags,\nfacts, computed_values, conflicts"]
        QD_S["Qdrant: Narrative Search\nagent_lab_source_passages\n(BAAI/bge-base-en-v1.5, 768d + RBAC payload)"]
    end

    subgraph P2["Pillar 2: Single-Pool Source & Fact Agent (Target Architecture)"]
        P2_S0["Stage 0: Multi-Format Sheet Perception\n(Banner Meta, Merged Cells, Side-by-Side Split, SHA-256)"]
        P2_S1["Stage 1: Sheet/Doc Profiler &\nSemantic Router (Per Sheet)"]
        P2_S2["Stage 2: Dual-Loop Fact & Entity Agent\n(Column Map, Entity Dedupe, Pandas Aggregator)"]
        P2_S3["Stage 3: Generic Taxonomy Enrichment\n(UN SDGs, PO-PSO, CO-PO, NAAC Themes)"]
        P2_S4["Stage 4: Option-A Confidence Triage\n(>=0.85 Auto-Confirm | Review Queue)"]
        P2_S0 --> P2_S1 --> P2_S2 --> P2_S3 --> P2_S4
    end

    subgraph P3["Pillar 3: Verified Draft Generation Agent (Target Architecture)"]
        P3_PL["Stage 1: Topological Dependency Planner\n(Variable Graph + Cross-Criterion Bus)"]
        P3_DT["Stage 2: Deterministic Tables, Python Math,\nRollup Matrices & Pre-Draft Gap Card"]
        P3_WR["Stage 3: Dual-Loop Narrative Writer +\n4-Gate Faithfulness Critic"]
        P3_PL --> P3_DT --> P3_WR
    end

    PDF --> P1_S0
    P1_LK --> PG_T
    P1_LK --> QD_T

    POOL --> P2_S0
    CTX --> P2_S1
    QD_T -. "Semantic routing" .-> P2_S1
    PG_T -. "data_slots & rules" .-> P2_S2
    P2_S4 --> PG_S
    P2_S4 --> QD_S

    CTX --> P3_PL
    PG_T --> P3_PL
    PG_S --> P3_DT
    QD_S -. "RBAC-filtered passages" .-> P3_WR
    P3_WR --> OUT["Verified Draft + Inline Citations +\nConflict/Gap Flags + Eval Scorecard"]
```

---

## 3. Infrastructure & Deployment Topology

All sandbox development runs completely isolated from production `EkamVistar_Niriksha` databases and collections, while mirroring production services so migration is a configuration swap.

```mermaid
flowchart LR
    subgraph UI["Studio Web UI & CLI (FastAPI / Uvicorn :8090)"]
        TAB1["Tab 1: Document Gateway\n(Pillar 1 — Implemented)"]
        TAB2["Tab 2: Source Pool & Review\n(Pillar 2 — Target)"]
        TAB3["Tab 3: Draft Studio & Evals\n(Pillar 3 — Target)"]
    end

    subgraph ENGINE["Python 3.13 Agent Runtime (LangGraph + FastAPI)"]
        GW["RunPodVisionToolGateway\n(Dual-Mode Tool Calling + Vision)"]
        EMB["fastembed Local ONNX\nBAAI/bge-base-en-v1.5 (768-dim)"]
        PY["Deterministic Sandboxes\n(Pandas + simpleeval AST)"]
    end

    subgraph REMOTE["Remote Inference (Approved Production Spec)"]
        RP["RunPod Endpoint\nmuse-glimmer-1.5-30b (Vision)\n262K ctx | 32K out | 300s | Conc=3"]
    end

    subgraph STORAGE["Isolated Sandbox Persistence (Docker + Local Vault)"]
        PG["PostgreSQL (:5433)\nDB: agent_lab_db\n(Main niriksha DBs untouched)"]
        QD["Qdrant (:6333)\nagent_lab_template_vectors\nagent_lab_prequal_vectors\nagent_lab_source_passages"]
        FS["Local Disk Vault\nsandbox_data/vault/\nsandbox_data/checkpoints/\nsandbox_data/cache/"]
    end

    UI --> ENGINE
    GW --> RP
    ENGINE --> EMB
    ENGINE --> PY
    ENGINE --> PG
    ENGINE --> QD
    ENGINE --> FS
```

### Runtime Model & Embedding Specification (Locked)

| Component | Locked Specification | Why |
|---|---|---|
| **LLM / VLM** | RunPod `muse-glimmer-1.5-30b` (`262,144` context, `90,000` safe prompt chars, `32,768` max output, `300s` timeout, max concurrency `3`) | Company-approved multimodal model supporting both native vision crops and structured tool calling. |
| **Embedding Model** | `BAAI/bge-base-en-v1.5` (768-dim Cosine via `fastembed` local ONNX) | Shared identical vector space across Pillar 1 templates and Pillar 2 source passages; zero per-token embedding cost. |
| **Math & Data Sandboxes** | `simpleeval` (AST formula execution) + restricted `Pandas` runner | Eliminates hallucinated arithmetic and enables exact filtering, deduplication, and matrix rollups. |

---

## 4. Security, Multi-Tenancy & RBAC Model

Per stakeholder requirements (Latish & Priya Ma'am):
- **Pillar 1 (Templates):** Global / framework-level (`NBA`, `NAAC`, `NIRF`). No department RBAC restriction needed; templates are read-only reference blueprints shared across engagements.
- **Pillar 2 & Pillar 3 (Sources & Drafts):** Strictly scoped by **Tenant & Org Hierarchy**:
  - Every `source_documents`, `source_records`, `entities`, `facts`, and Qdrant `agent_lab_source_passages` entry carries `org_id`, `engagement_id`, `department_id`, `program_id`, and `access_level` (`INSTITUTION | DEPARTMENT | PROGRAM`).
  - **Pre-Filter Enforcement:** Qdrant vector queries ALWAYS apply mandatory payload filters (`org_id`, `department_id`, `access_level`) *before* similarity ranking so unauthorized passages can never enter an LLM prompt.
  - **Cross-Criterion Read-Only Bus:** When a department-scoped section legitimately depends on another criterion or allied cluster (e.g., `5.3` importing `RF` from `5.1`, or `4.1` referencing `2.3`, or `5.1` summing Allied Department `AS`/`AF`), Pillar 3 reads only **verified scalar/summary `facts` or `computed_values`** via the Bridge — never leaking raw unauthorized files across departments.
