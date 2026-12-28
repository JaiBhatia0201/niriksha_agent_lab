# 02 — High-Level Design (HLD)

> **Audience:** Senior Leads, Backend Engineers, AI Engineers, Domain Reviewers  
> **Scope:** Component boundaries, Pillar 1 readiness upgrades, Pillar 2's 5-stage pipeline, generic taxonomy/SDG enrichment, and Pillar 3's draft assembly flow.

---

## 1. Pillar 1 Readiness Upgrades (Prerequisite to Pillar 2)

Pillar 1 v1 already extracts verified `SectionRequirementContract` bundles (with vision crops, Annexures in `context.reference_blocks`, separate format-only `reference_examples`, and `BAAI/bge-base-en-v1.5` vectors). Auditing the live 62-page NBA GAPC V4.0 run identified five targeted upgrades needed before Pillar 2 consumes Pillar 1 outputs:

1. **Compile `data_slots` ("List of Blanks"):** Normalize each section's tables, formulas, and narrative evidence requirements into relational `data_slots` rows so Pillar 2 and Pillar 3 can query *"what is filled vs. what is still missing for CSE in 2025–26?"* in a single SQL `LEFT JOIN`.
2. **Formula Input & Cross-Section Link Critic Gate:** Reject and retry inside the Pillar 1 loop whenever a formula references an undeclared variable (e.g., `avg_sfr` vs. `Average_SFR`) or an import points to a section that does not export that symbol.
3. **Missing-Table Completeness Check:** Fail deterministic verification if Stage 0 detected a table region/caption on a section's page(s) while the submitted contract returned zero `tables` (prevents silent table drops like `A.1`).
4. **Deterministic Framework Naming & Qdrant Text Ordering:** Lock one canonical `framework_code` per PDF version (preventing duplicate copies across runs) and place **table captions, column headers, and `data_slots` meanings first** in `agent_lab_template_vectors` so Excel headers match strongly before any embedding truncation.
5. **Live Terminal Event Fix:** Align `src/api.py` progress logging to read `ev["type"]` (matching `loop_graph.py`) so every round prints live progress.

---

## 2. The 8 General Institutional Source Archetypes

Analysis of 244 real college files (`Criteria-1`, `Criteria-4`, `Criteria-5`), 16 faculty `PinPoints` items, and 3 manual VESIT draft pages established **8 universal source archetypes** Pillar 2 must handle across *any* college or framework:

| # | Source Archetype | Real-World Characteristics |
|---|---|---|
| 1 | **Multi-Sheet Heterogeneous Workbooks** | 1 Excel with 15–25 unrelated tabs feeding 10+ sections across multiple criteria; tab names shift yearly; empty/scratch/duplicate tabs (`Sheet13`, `Copy of...`). |
| 2 | **Complex & Legacy Spreadsheets** | `.xlsx`, legacy `.xls`, `.ods`, `.csv` with 3–5 banner rows (with typos like `"Deaprtment"`), 2–3 tier merged headers, vertically merged blank cells, side-by-side tables, and embedded hyperlinks. |
| 3 | **Multi-Year / Batch-Scoped Registers** | 10–15 years of admission, merit, backlog/failure, dropout, TNG, and faculty rosters where the same person appears with spacing/title/prefix drift (`Dr.Nupur Giri` vs `Dr. Nupur Giri`, `/NAME`). |
| 4 | **Scattered Activity & Event Logs** | Separate sheets per teacher, club, division, or semester (ICT tools, internships, projects, hackathons, FDPs, publications) often missing SDG/PO/PSO tags or DOI/ISBN proof. |
| 5 | **Formal Narrative & Policy Documents** | Syllabi, IQAC/governance policies, BoS/DCS minutes, placement write-ups, index files, and prior accreditation drafts (`.docx`, `.pdf`). |
| 6 | **Scanned / Image-Heavy Documentary Proofs** | Signed lab registers, stamped eligibility lists, degree/experience letters, admission proofs, timetables (sometimes splitting tables mid-row across pages). |
| 7 | **Noisy Folder Dumps** | Duplicate `(1)` / `Copy of` files, lock files (`.~lock.*`), `.zip` backups, non-evidence files (`.py`), and out-of-window historical years (`2011–2021`). |
| 8 | **Cross-Cutting Derived Synthesis Reports** | Reports absent from any single raw file (e.g., 17-SDG matrix or PO–PSO coverage profiles requiring many-to-many tagging, dual denominators, set-union coverage, and gap action plans). |

---

## 3. The 4 Universal Accreditation Patterns (Zero Hardcoding)

Every section in **NBA, NAAC, NIRF, or ABET** maps to one or more of **4 universal `data_slots` fill patterns**. Pillar 2 reads the pattern from Pillar 1 dynamically:

| Pattern | `fill_mode` in `data_slots` | How Pillar 2 Fills It | Examples (Multi-Framework) |
|---|---|---|---|
| **1. Direct Row Table** | `direct_table` | Maps source columns -> Pillar 1 `leaf_columns`, deduplicates rows, enforces exclusions. | NBA `Table 5A` Faculty Roster, `6.2.4` Grants; NAAC `3.3.1` Research Papers |
| **2. Count / Aggregate Metric** | `counted` | Resolves canonical `entities` across sheets, applies Python/Pandas filters/caps/counts to produce scalar `facts`. | NBA `5.1` SFR (`S`, `F`, `FF`), `4.1` Enrollment, `4.6` Placement; NAAC `2.4.1` PhD % |
| **3. Narrative & Exhibit Proof** | `narrative_evidence` | Indexes verified passages in Qdrant + Postgres `source_records`, linked to checklist slots and proof pointers. | NBA `9.3` Feedback, `2.1` T&L, `7.1–7.5` Lab Logs; NAAC QlM Qualitative Metrics |
| **4. Derived Taxonomy Matrix** | `taxonomy_matrix` | Stores row-level `entities` + many-to-many `entity_tags` (`INSTITUTE_EXPLICIT` + `AI_INFERRED`), then Python computes rollups. | NBA `2.7` 17-SDG Matrix, `9.11` SDGs, PO–PSO Reports; NAAC Cross-Cutting Issues |

*(Calculated fields use `fill_mode = formula` and cross-section dependencies use `fill_mode = borrowed`, both resolved deterministically in Python.)*

---

## 4. Pillar 2 High-Level Pipeline (5 Stages)

```mermaid
flowchart TD
    IN["Uploaded Pool Files\n(Single Pool + EngagementContext)"] --> S0

    subgraph S0["Stage 0: Lossless Multi-Format Perception (Deterministic Python)"]
        F1["Filter Noise & Dedupe\n(Skip .~lock.*, .py, .zip; hash file_sha256)"]
        F2["Spreadsheet Engine (.xlsx / .xls / .ods / .csv)\nPer-Sheet Split | Banner Meta | Forward-Fill\nMulti-Tier Headers | Side-by-Side Split | Hyperlinks"]
        F3["Doc & Vision Engine (.pdf / .docx / Images)\nPyMuPDF + Docling + PNG Crops + python-docx"]
        F1 --> F2
        F1 --> F3
    end

    S0 -->|"Lossless raw rows & passages\n-> Postgres source_records"| S1

    subgraph S1["Stage 1: Sheet/Doc Profiler & Semantic Router"]
        R1["Skip empty / scratch / duplicate tabs\n(Sheet13, Copy of...)"]
        R2["Embed (Banner + Headers + 5 Sample Rows)\nwith BAAI/bge-base-en-v1.5 -> Qdrant Top-K Sections"]
        R3["Agent checks candidate Pillar 1 data_slots\n& enforces Engagement Time Window (CAY/LYG/CFY)"]
        R1 --> R2 --> R3
    end

    S1 --> S2

    subgraph S2["Stage 2: Dual-Loop Extraction & Entity Agent (Act -> Observe -> Decide -> Repeat)"]
        E1["Semantic Column Mapping\n(Headers + Sample Values -> data_slots / leaf_columns)"]
        E2["Entity Resolution & Deduplication\n(Faculty, Students, Projects, Papers, Labs, Courses)"]
        E3["Python/Pandas Aggregation & Exclusions\n(TFWS/J&K, Internships, Published-Only, Caps)"]
        E4["Cross-File & Cross-Section Conflict Detector\n(File A vs B; Research vs Consultancy; Lab 7.1 vs 7.5)"]
        E1 --> E2 --> E3 --> E4
    end

    S2 --> S3

    subgraph S3["Stage 3: Generic Post-Extraction Taxonomy Enrichment"]
        T1{"Explicit tag in\nsource column?"}
        T1 -->|"Yes"| T2["Python Normalize & Preserve\n(mapping_source = INSTITUTE_EXPLICIT)"]
        T1 -->|"No / Partial"| T3["BAAI Shortlist + 30B LLM Multi-Label Tagging\n+ 1-Line Justification + Anti-Spam Critic\n(mapping_source = AI_INFERRED)"]
        T2 --> T4["Store in entities + entity_tags\n(Python computes dual-denominator rollups)"]
        T3 --> T4
    end

    S3 --> S4

    subgraph S4["Stage 4: Option-A Confidence Triage & Incremental Bridge Commit"]
        C1{"Confidence >= 0.85\n& All Checks Pass\n& No Conflict/AI Tag?"}
        C1 -->|"Yes"| C2["AUTO-CONFIRMED\nReady for Pillar 3"]
        C1 -->|"No"| C3["Tab 2 Needs-Review Queue\n(Low-conf maps, Conflicts,\nMissing Proofs, AI_INFERRED tags)"]
    end
```

---

## 5. End-to-End Cross-Pillar Sequence (Upload -> Review -> Draft)

```mermaid
sequenceDiagram
    actor Coord as Faculty Coordinator
    participant UI as Studio UI (Tabs 1-3)
    participant P1 as Pillar 1 (Template Agent)
    participant Bridge as Shared Bridge (Postgres + Qdrant)
    participant P2 as Pillar 2 (Source Agent)
    participant P3 as Pillar 3 (Draft Agent)

    Coord->>UI: 1. Upload Accreditation PDF (Tab 1)
    UI->>P1: Run Dual-Loop Template Ingestion
    P1->>Bridge: Save template_sections, data_slots, formulas, BAAI vectors
    Bridge-->>UI: Template Ready (VERIFIED)

    Coord->>UI: 2. Upload Source Pool + Set CAY/Dept (Tab 2)
    UI->>P2: Incremental Ingest (by file_sha256)
    P2->>Bridge: Save lossless source_records
    P2->>Bridge: Query BAAI template_vectors per sheet
    Bridge-->>P2: Candidate sections + data_slots + exclusion rules
    P2->>P2: Dual-Loop Extract + Entity Resolve + Pandas Math + Taxonomy Tagging
    P2->>Bridge: Commit entities, entity_tags, facts, conflicts, source_passages
    Bridge-->>UI: Option-A Triage Summary (Auto-Confirmed vs Needs Review)

    opt Coordinator Reviews Flagged Items (Soft Gate)
        Coord->>UI: Confirm column map / resolve conflict / edit AI_INFERRED SDG tag
        UI->>Bridge: Persist human resolution & re-compute affected slots
    end

    Coord->>UI: 3. Generate Section Draft (Tab 3)
    UI->>P3: Request Draft (section_code, dept, engagement_id)
    P3->>Bridge: SQL LEFT JOIN data_slots x facts + RBAC-filtered Qdrant passages
    P3->>P3: Python Math & Tables -> Dual-Loop Writer -> 4-Gate Critic
    P3-->>UI: Verified Draft (Tables + Cited Prose + [MISSING] Flags + Eval Score)
```

---

## 6. Pillar 3 High-Level Consumption Model (Preview)

Because the Bridge guarantees clean, typed, provenance-backed data, Pillar 3 follows a deterministic-first 3-stage flow:

```mermaid
flowchart LR
    B["Shared Bridge\ndata_slots + facts +\nentities + entity_tags +\nRBAC source_passages"] --> S1["Stage 1: Topological Planner\nResolve variable order\n(5.1 -> 5.2 / 5.3 -> 6.1.2.2)\n& Cross-Criterion Bus"]
    S1 --> S2["Stage 2: Deterministic Assembly (0 LLMs)\n• Fill tables from facts / entities\n• Run simpleeval formulas\n• Compute dual-denominator SDG/PO matrices\n• Build Pre-Draft Gap & Conflict Card"]
    S2 --> S3["Stage 3: Dual-Loop Writer + 4-Gate Critic\n• Cover every mandatory_dimension\n• Use Annexure definitions (reference_blocks)\n• Follow reference_examples format ONLY\n• Gate 1: Number Lineage (Python)\n• Gate 2: Citation Verification (Python)\n• Gate 3: Example-Number Leak Check (Python)\n• Gate 4: Rubric & Faithfulness (LLM Critic)"]
    S3 --> OUT["Verified Section Draft\n+ Soft-Gate Flags\n+ Print-Clean Tables"]
```
