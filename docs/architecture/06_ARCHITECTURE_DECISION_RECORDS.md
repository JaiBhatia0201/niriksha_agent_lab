# 06 — Architecture Decision Records (ADRs)

> **Audience:** Senior Leads, Architects, Future Contributors  
> **Scope:** Concise log of locked architectural decisions, alternatives evaluated, and rationale across Pillars 1, 2, 3, and the Shared Bridge.

---

## ADR-01: Relational `data_slots` ("List of Blanks") as the Pillar 1 -> Pillar 2 -> Pillar 3 Bridge

- **Status:** Accepted
- **Context:** Pillar 1 v1 stored each section as a single JSON document (`contract_json`), making it impossible to run fast SQL gap queries (*"which values are still missing for CSE in 2025–26?"*) or bind specific table cells (`Table 5.1.2`, row `S`, col `CAY`) to formula symbols (`S1`).
- **Decision:** Compile every Pillar 1 `SectionRequirementContract` into normalized relational `data_slots` rows supporting 6 universal `fill_mode`s (`direct_table`, `counted`, `narrative_evidence`, `taxonomy_matrix`, `formula`, `borrowed`).
- **Alternatives Rejected:** Passing raw `contract_json` blobs directly into Pillar 2/3 prompts (recreates original Niriksha's draft-time guesswork and 3,669-line patch sprawl).
- **Consequences:** Single SQL `LEFT JOIN` resolves both filled values and missing gaps for *any* section in *any* framework (`NBA`, `NAAC`, `NIRF`).

---

## ADR-02: PostgreSQL for Authoritative Truth, Qdrant Strictly for Semantic Search (`BAAI/bge-base-en-v1.5`)

- **Status:** Accepted
- **Context:** Naive RAG systems chunk Excel tables into vector databases, destroying row structure and causing LLMs to hallucinate totals.
- **Decision:** PostgreSQL holds 100% of structured truth (`data_slots`, `source_records`, `entities`, `facts`, `computed_values`, `conflicts`). Qdrant uses **`BAAI/bge-base-en-v1.5`** (768-dim Cosine, identical across all collections) strictly for routing sheets to candidate sections and retrieving RBAC-filtered narrative passages. **Numbers are never read from Qdrant.**
- **Alternatives Rejected:** Deterministic hash embeddings (failed synonym matching like *"Course Exit Survey"* -> *"Feedback Analysis"*); storing numeric tables in Qdrant.
- **Consequences:** Qdrant can be rebuilt deterministically from Postgres (`0` LLM calls); RBAC payload pre-filters prevent cross-department data leakage.

---

## ADR-03: Deterministic Python-Only Arithmetic (`Pandas` + `simpleeval`)

- **Status:** Accepted
- **Context:** LLMs reliably miscount rows, misapply caps (e.g., 110% lateral entry cap), and make rounding errors on multi-step formulas (`SFR`, `FQI`, `API`, dual-denominator SDG percentages).
- **Decision:** All counting, deduplication, filtering, capping, formula execution, and matrix aggregation run in restricted Python sandboxes (`Pandas` in Pillar 2, `simpleeval` in Pillar 1 & 3). LLMs handle semantic classification, column mapping, taxonomy inference, and narrative drafting around locked numbers.
- **Consequences:** 100% reproducible, auditable arithmetic backed by `source_record_ids`.

---

## ADR-04: Soft Gate on the Bridge + Option-A Confidence Triage (`>= 0.85`)

- **Status:** Accepted
- **Context:** Real faculty pools always have occasional missing proofs, minor cross-file discrepancies, and busy coordinators who cannot manually approve 500 routine mappings.
- **Decision:**
  1. **Option-A Triage (Pillar 2):** Auto-confirm mappings/facts with confidence `>= 0.85` that pass all deterministic Python checks. Route only low-confidence items (`< 0.85`), cross-file conflicts, missing proofs, and `AI_INFERRED` taxonomy tags to the Tab 2 "Needs Review" queue.
  2. **Soft Gate (Pillar 3):** Do not block drafting when a conflict or missing artifact exists. Use the highest `trust_tier` source (`Official Signed PDF/ERP > Dept Excel > Word Doc`) with a visible warning badge, and emit explicit `[MISSING EVIDENCE: ...]` placeholders for empty `data_slots`.
- **Alternatives Rejected:** Hard Gate blocking all drafting until 100% perfection; Option-B requiring manual confirmation of every single column and fact.
- **Consequences:** Institutes get immediate, usable Drafts-with-Flags and can iterate section-by-section as missing proofs arrive.

---

## ADR-05: Per-Sheet Routing & Incremental `file_sha256` Ingestion (`Approach A`)

- **Status:** Accepted
- **Context:** Real college folders contain 200+ files where a single workbook has 18 tabs spanning Criteria 5 and 6, and coordinators frequently re-upload one corrected Excel file.
- **Decision:** Parse and route **at the sheet level**, track every upload by `file_sha256`, union/deduplicate multi-year sheets automatically via `entities`, and on file replacement re-run **only the sections touched by that file**.
- **Alternatives Rejected:** File-level routing (misses cross-criterion multi-tab workbooks); full-pool wipe-and-rerun on every edit (too slow and expensive on 200+ files).
- **Consequences:** Fast incremental updates, clean handling of duplicate `(1)` / `Copy of` files, and zero cross-criterion blind spots.

---

## ADR-06: Generic Many-to-Many Taxonomy Enrichment (`entities` -> `entity_tags`)

- **Status:** Accepted
- **Context:** Faculty voice notes and manual VESIT drafts revealed that colleges need automated mapping not just for **17 UN SDGs** (Criterion 2.7 / 9.11), but also for **PO–PSO** (internships, SWAYAM/NPTEL, case studies) and **CO–PO** — and one activity frequently maps to 1–5 tags.
- **Decision:** Store row-level canonical `entities` (with `cohort_or_division`, `participant_count`, `duration_days`) linked via a generic many-to-many `entity_tags` table (`taxonomy`, `tag_code`, `mapping_source = INSTITUTE_EXPLICIT | AI_INFERRED | HUMAN_CONFIRMED`, `justification`). Never overwrite explicit institute mappings; auto-infer missing ones with a 1-line justification and anti-spam Critic.
- **Alternatives Rejected:** Hardcoding a single `sdg` column on projects (breaks multi-label dual-denominator math and doesn't generalize to PO–PSO or NAAC Cross-Cutting Issues).
- **Consequences:** One generic engine powers SDG matrices, PO–PSO reports, CO–PO mapping, and NAAC thematic rollups with exact dual-denominator math (`% of activities` vs `% of total tags`), set-union coverage (`X/17`), and `avg (min–max)`.

---

## ADR-07: Embedded Excel Hyperlinks Stored as Metadata-Only (v1)

- **Status:** Accepted
- **Context:** Real college Excels (`Lecture and Lab plan`, `Criterion 4 Data entry`) contain cells labeled `"syllabus link"` or `"LINK"` hyperlinked to external Google Drive URLs.
- **Decision:** In v1, Stage 0 extracts and persists hyperlink URLs in `source_records.hyperlinks_json` and flags `"External link not uploaded to local pool"` in the Gap/Review card without silently crawling external Drive links.
- **Alternatives Rejected:** Auto-crawling arbitrary external URLs during ingestion (introduces auth failures, scope creep, and unbounded download risks).
- **Consequences:** Predictable, auditable ingestion; optional user-triggered Drive import can be added cleanly in v2 if desired.
