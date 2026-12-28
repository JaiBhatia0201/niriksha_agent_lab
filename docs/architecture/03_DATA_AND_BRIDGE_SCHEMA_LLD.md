# 03 — Data Model & Shared Bridge Schema (LLD)

> **Audience:** Backend Engineers, Database Engineers, AI Engineers  
> **Scope:** Exact PostgreSQL relational schema, Qdrant vector collection schemas, RBAC pre-filtering rules, provenance lineage, and canonical SQL queries powering the **Shared Bridge**.

---

## 1. Storage Responsibility Split

| Store | Role | What Lives Here | What NEVER Lives Here |
|---|---|---|---|
| **PostgreSQL (`agent_lab_db`)** | **Source of Truth** | Templates, `data_slots`, formulas, engagements, source metadata, raw `source_records`, column maps, `entities`, `entity_tags`, `facts`, `computed_values`, `conflicts` | Dense 768-dim float vectors |
| **Qdrant (`:6333`)** | **Semantic Search Index Only** | `agent_lab_template_vectors`, `agent_lab_prequal_vectors`, `agent_lab_source_passages` (`BAAI/bge-base-en-v1.5`, 768-dim Cosine) | Authoritative numbers, formulas, scoring brackets, full raw tables |
| **Local Vault (`sandbox_data/`)** | **Immutable Snapshots & Cache** | Canonical bundle JSON, SHA-256 PDF perception cache, PNG crops, LangGraph checkpoints, HTML eval scorecards | Unindexed ad-hoc mutable state |

> **Golden Rule:** Every Qdrant point carries a foreign key back to a PostgreSQL primary key (`template_section_id`, `gate_rule_id`, or `source_record_id`). Qdrant can be wiped and rebuilt deterministically from PostgreSQL at any time with zero LLM calls.

---

## 2. Complete PostgreSQL Entity-Relationship Diagram

```mermaid
erDiagram
    template_versions ||--o{ template_sections : contains
    template_versions ||--o{ gate_rules : defines
    template_versions ||--o{ engagements : governs
    template_sections ||--o{ template_tables : defines
    template_sections ||--o{ data_slots : declares
    template_sections ||--o{ formulas : specifies

    engagements ||--o{ source_documents : scopes
    engagements ||--o{ entities : scopes
    engagements ||--o{ facts : scopes
    engagements ||--o{ computed_values : scopes
    engagements ||--o{ conflicts : tracks

    source_documents ||--o{ source_records : splits_into
    source_documents ||--o{ column_mappings : maps
    entities ||--o{ entity_tags : tagged_with
    data_slots ||--o{ facts : filled_by
    data_slots ||--o{ computed_values : calculated_for
    data_slots ||--o{ conflicts : flagged_on

    template_versions {
        uuid id PK
        string framework_code
        string pdf_sha256
        string contract_version
        boolean is_active
        jsonb reference_blocks_json
    }

    template_sections {
        uuid id PK
        uuid template_version_id FK
        string section_code
        string parent_code
        string title
        float marks
        string scope
        text intent_summary
        string verification_status
        jsonb contract_json
    }

    template_tables {
        uuid id PK
        uuid section_id FK
        string table_id
        text caption
        string archetype
        jsonb header_rows_json
        jsonb leaf_columns_json
        jsonb fixed_rows_json
    }

    data_slots {
        uuid id PK
        uuid template_version_id FK
        string section_code
        string symbol
        text meaning
        string data_type
        string unit
        boolean per_year
        string time_clock
        string scope
        string fill_mode
        string table_id
        string table_row_key
        string table_col_key
        jsonb exclusion_rules_json
        string borrowed_from_section
    }

    formulas {
        uuid id PK
        uuid template_version_id FK
        string section_code
        string target_symbol
        text expression
        jsonb input_symbols_json
        jsonb brackets_json
    }

    gate_rules {
        uuid id PK
        uuid template_version_id FK
        string rule_code
        string title
        text pass_expression
        text verbatim_quote
        int page_number
    }

    engagements {
        uuid id PK
        uuid template_version_id FK
        string org_id
        string department_id
        string program_id
        string cay_label
        jsonb clock_map_json
        jsonb allied_cluster_json
    }

    source_documents {
        uuid id PK
        uuid engagement_id FK
        string file_sha256
        string original_filename
        string file_ext
        string doc_type
        string department_id
        string program_id
        string access_level
        string trust_tier
        string status
        jsonb banner_metadata_json
    }

    source_records {
        uuid id PK
        uuid document_id FK
        string sheet_or_page
        int row_or_block_index
        string record_kind
        jsonb raw_json
        text raw_text
        jsonb hyperlinks_json
    }

    column_mappings {
        uuid id PK
        uuid document_id FK
        string sheet_name
        string section_code
        string source_header
        string target_slot_or_col
        float confidence
        string status
        string confirmed_by
    }

    entities {
        uuid id PK
        uuid engagement_id FK
        string entity_type
        string canonical_key
        string display_name
        string department_id
        string cohort_or_division
        string academic_year
        int participant_count
        float duration_days
        jsonb attributes_json
        jsonb source_record_ids_json
    }

    entity_tags {
        uuid id PK
        uuid entity_id FK
        string taxonomy
        string tag_code
        string mapping_source
        float confidence
        text justification
        string status
        string confirmed_by
    }

    facts {
        uuid id PK
        uuid engagement_id FK
        uuid slot_id FK
        string department_id
        string academic_year
        jsonb value_json
        string status
        float confidence
        string method
        jsonb source_record_ids_json
        jsonb entity_ids_json
        boolean proof_verified
        text missing_proof_note
    }

    computed_values {
        uuid id PK
        uuid engagement_id FK
        uuid slot_id FK
        string academic_year
        jsonb value_json
        text formula_expression
        jsonb input_fact_ids_json
        string status
    }

    conflicts {
        uuid id PK
        uuid engagement_id FK
        uuid slot_id FK
        string conflict_kind
        jsonb candidate_fact_ids_json
        uuid selected_fact_id
        string resolution_status
        string resolved_by
        text resolution_note
    }
```

---

## 3. End-to-End Data Lineage & Provenance Chain

Every number, table cell, and narrative claim in a final accreditation draft must trace backward through an unbroken provenance chain to exact files, sheets/pages, and row numbers:

```mermaid
flowchart LR
    DOC["source_documents\n(Faculty Details.xlsx\nsha256=a9f3...)"] --> REC["source_records\n(Sheet '2025-26', Rows 2..45\nLossless raw JSON)"]
    REC --> ENT["entities\n(44 deduplicated faculty\n'Dr.Nupur Giri' == 'Dr. Nupur Giri')"]
    ENT --> FACT["facts\n(Slot F=44, FF=8\nstatus=AUTO_CONFIRMED)"]
    FACT --> COMP["computed_values\n(SFR = 720 / (44 - 8) = 20.0\nPython simpleeval)"]
    COMP --> DRAFT["Pillar 3 Draft\nTable 5.1.2 + Cited Prose\n[Faculty Details.xlsx, 2025-26, R2-45]"]
```

---

## 4. Key Enumerations & Contract Semantics

### `data_slots.fill_mode`
| Value | Meaning | Produced By |
|---|---|---|
| `direct_table` | Tabular row mapping into `template_tables.leaf_columns` | Pillar 2 Stage 2 |
| `counted` | Scalar count/sum/average computed over deduplicated `entities` | Pillar 2 Stage 2 (Pandas) |
| `narrative_evidence` | Qualitative proof checklist item backed by `source_passage_vectors` | Pillar 2 Stage 2 |
| `taxonomy_matrix` | Derived multi-label rollup over `entities + entity_tags` (e.g., 17-SDG or PO–PSO matrix) | Pillar 2 Stage 3 + Pillar 3 Python |
| `formula` | Derived value computed via `formulas.expression` (`simpleeval`) | Pillar 3 Stage 2 (Python) |
| `borrowed` | Cross-section imported variable (e.g., `5.3` importing `RF` from `5.1`) | Pillar 3 Stage 1 (Dependency Bus) |

### `source_documents.trust_tier` (Used by Soft Gate Conflict Ranking)
1. `OFFICIAL_SIGNED_OR_ERP` — Signed PDFs, university exam gazettes, ERP exports (highest default priority).
2. `STRUCTURED_DEPT_SHEET` — Department Excel registers (`Faculty Details.xlsx`, `Batch 2022-2026.xlsx`).
3. `NARRATIVE_OR_DRAFT` — Word docs, index files, unstructured write-ups (lowest priority).

### `entity_tags.mapping_source`
- `INSTITUTE_EXPLICIT` — Already present in the uploaded college file; Python normalizes format only and preserves it.
- `AI_INFERRED` — Inferred by BAAI shortlist + 30B LLM with 1-line justification; queued in Tab 2 for optional 1-click coordinator edit.
- `HUMAN_CONFIRMED` — Coordinator verified or edited an `AI_INFERRED` tag.

---

## 5. Qdrant Vector Collection Schemas (`BAAI/bge-base-en-v1.5`, 768-dim Cosine)

### 5.1 `agent_lab_template_vectors` (Pillar 1 -> Pillar 2 Routing)
- **Embedded Text Ordering (Header-First to Avoid Truncation):**
  1. `Section {section_code}: {title}`
  2. `Tables & Headers: {table_captions + leaf_column_labels + fixed_rows}`
  3. `Data Slots: {symbol}: {meaning}` (e.g., `FF: faculty with 100% first-year teaching load`)
  4. `Intent & Expected Artifacts: {intent_summary} | {expected_evidence_artifacts}`
- **Payload Fields (Indexed for Pre-Filtering):**
  `template_version_id`, `framework_code`, `section_code`, `criterion`, `scope`, `entity_grain`, `time_clock`, `source_pages`, `verification_status`, `is_active`.

### 5.2 `agent_lab_prequal_vectors` (Pre-Qualifier Gate Rules)
- **Embedded Text:** `{rule_code}: {title} | {pass_expression} | {verbatim_quote}`
- **Payload:** `template_version_id`, `framework_code`, `rule_code`, `title`, `pass_expression`.

### 5.3 `agent_lab_source_passages` (Pillar 2 -> Pillar 3 Narrative Retrieval)
- **Embedded Text:** Clean passage / policy excerpt / meeting minute block (or short sheet-level profile summary for discovery; **never** raw numeric spreadsheet rows).
- **Mandatory Payload Fields (Pre-Filtered BEFORE Ranking):**
  `org_id`, `engagement_id`, `document_id`, `source_record_id`, `department_id`, `program_id`, `access_level`, `academic_year`, `doc_type`, `candidate_sections[]`, `sheet_or_page`.

---

## 6. Canonical Bridge SQL Queries

### 6.1 Single-Query Fact Fetch & Gap Detection (Works for Numeric AND Narrative Sections)
```sql
SELECT
    s.id              AS slot_id,
    s.symbol,
    s.meaning,
    s.fill_mode,
    f.academic_year,
    f.value_json,
    f.status          AS fact_status,
    f.proof_verified,
    f.missing_proof_note
FROM data_slots s
LEFT JOIN facts f
       ON f.slot_id = s.id
      AND f.engagement_id = :engagement_id
      AND f.department_id = :department_id
      AND (s.per_year = FALSE OR f.academic_year = ANY(:active_years))
WHERE s.template_version_id = :active_template_version_id
  AND s.section_code = :section_code
ORDER BY s.symbol, f.academic_year;
```
- Rows with `f.value_json IS NULL` automatically populate the **Missing Evidence Gap List**.
- Rows with `f.proof_verified = FALSE` populate the **Missing Proof Warning Badge** (e.g., missing DOI/ISBN or higher-studies admission letter).

### 6.2 Dual-Denominator Taxonomy Matrix Query (Criterion 2.7 SDGs / PO–PSO / NAAC Themes)
```sql
-- Computes entity counts (n_activities) AND multi-label tag counts (n_tags) per cohort & tag
SELECT
    e.cohort_or_division,
    t.tag_code,
    COUNT(DISTINCT e.id)                  AS entities_mapped,
    COUNT(t.id)                           AS tag_assignments,
    SUM(COALESCE(e.participant_count, 0)) AS participants
FROM entities e
JOIN entity_tags t
  ON t.entity_id = e.id
 AND t.taxonomy = :taxonomy   -- e.g. 'UN_SDG' or 'PO_PSO'
 AND t.status IN ('AUTO_CONFIRMED', 'HUMAN_CONFIRMED', 'NEEDS_REVIEW')
WHERE e.engagement_id = :engagement_id
  AND e.department_id = :department_id
  AND e.academic_year = :academic_year
GROUP BY e.cohort_or_division, t.tag_code;
```
Python computes exact set-union unique coverage (`X / 17`), dual-denominator percentages (`% of projects` vs `% of total tags`), and `avg (min–max)` directly from this snapshot so every summary table, matrix row, chart, and narrative profile stays 100% consistent.
