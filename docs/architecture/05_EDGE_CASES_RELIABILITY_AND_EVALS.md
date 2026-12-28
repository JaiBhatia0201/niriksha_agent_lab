# 05 — Real-World Edge Cases, Reliability & AI Evaluation Plan

> **Audience:** Senior Leads, Engineers, QA & Domain Coordinators  
> **Scope:** Complete catalog of real messy college data edge cases (derived from 244 real faculty files, all 9 criteria `PinPoints`, and 3 manual VESIT draft pages), failure-mode handling, Lecture 17/18 AI Evals, and our 2 end-to-end proof slices.

---

## 1. Real-World Source Edge-Case Handling Matrix

Every edge case below was observed directly in `real_samples/source_pool/` (244 files, 262.5 MB) and `real_samples/pinpoints/` (9 voice notes, 4 docs, 3 manual draft screenshots):

| Edge Case Category | Observed Real-World Example | Pillar 2 / Bridge Engineering Solution |
|---|---|---|
| **Multi-sheet cross-criterion workbooks** | `Criteria-5/Faculty Activities 2026-27.xlsx` has **18 tabs** feeding Criteria 5 & 6 (`6.1.1` through `6.2.6`). | Route **per sheet**, never per file. Each sheet gets its own header-first profile and Qdrant routing. |
| **Legacy & mixed file formats** | 40 `.xls`, 118 `.xlsx`, 1 `.ods`, 60 `.pdf`, 21 `.docx`, 1 `.jpeg`, 2 `.py` in one pool. | Stage 0 supports `.xlsx` (`openpyxl`), `.xls` (`xlrd`), `.ods` (`odfpy`), `.csv`, `.pdf` (`PyMuPDF`/`Docling`/Vision), `.docx` (`python-docx`); skips `.py`, `.~lock.*`, `.zip`. |
| **Banner rows, typos & merged cells** | 3–4 banner rows (`"Deaprtment of Computer Engineering"`), 3-tier merged headers (`"SACTION INTAKE"`), vertically blank `Sem` cells (`Lecture and Lab plan`). | Stage 0 extracts top banner metadata (`institution`, `dept`, `AY`), forward-fills vertically merged key columns, and uses multi-tier header detection. |
| **Side-by-side multi-table sheets** | `Table -4C_BE_API_CALCULATION.xlsx` puts FE/DSE list in cols A–D and SEM VII results in cols E–I separated by a blank column. | Stage 0 detects empty separator columns / repeating `Sr. No.` anchors and splits into distinct logical sub-tables per sheet. |
| **Scratch, empty & duplicate files/tabs** | `Sheet13` (0 rows), `Sheet23`, `Copy of Syllabus Setting`, `fe & dse merit list 2023-24(1).xlsx`. | Exact duplicates skipped via `file_sha256`; empty tabs skipped; near-duplicate files/tabs flagged for conflict/revision review instead of double-counting. |
| **Embedded Excel hyperlinks** | `"syllabus link"`, `"Lecture Plan"`, `"LINK"` index tabs pointing to Google Drive URLs. | **v1 Policy:** Extract URL into `source_records.hyperlinks_json` + emit gap warning `"External link not uploaded to local pool"`. Never silently crawl external URLs. |
| **Person / entity name drift across years** | `Dr.Nupur Giri` (`2014-15`) vs `Dr. Nupur Giri` (`2015-16`); Mumbai Univ. leading `/` on female names (`/GALLANI HEMA...`). | Canonical entity normalizer strips titles/leading slashes/punctuation/extra spaces and matches on composite keys `(normalized_name + date_of_joining / seat_no / batch)`. |
| **15-year historical dumps** | `fe & dse merit list 2011-12` through `2025-26` dumped into one pool. | Stage 1 filters sheets against `EngagementContext` active clocks (`CAY/CAYm1/CAYm2`, `LYG..LYGm2`, `CFY..CFYm2`). Out-of-window sheets are archived, not counted. |
| **Strict cohort & exclusion rules** | SFR excludes TFWS/J&K supernumerary students; `4.6` excludes internships & counts 1 student with 3 offers ONCE; `4.7` excludes accepted-only papers & separates Student vs Faculty; `7.5` labs must exclude `7.1` labs. | Rules live in Pillar 1 `data_slots.exclusion_rules_json` and execute deterministically in Python/Pandas + Bridge Cross-Section Validator. |
| **Missing explicit SDG / PO–PSO tags** | Faculty voice notes (`2-1`, `2-3`, `2-6`, `2-7`): case studies, internships, SWAYAM certs, projects, hackathons lack SDG & PO–PSO tags. | Stage 3 Taxonomy Enrichment preserves `INSTITUTE_EXPLICIT` tags and generates justified `AI_INFERRED` multi-label tags (editable in Tab 2). |
| **Dual-denominator many-to-many math** | VESIT `Criteria 2.7` manual draft: 1 project maps to 1–5 SDGs (`n=82` projects vs `n=259` tags; set-union `17/17`; `avg (min–max)`). | Row-level `entities` + many-to-many `entity_tags` allow Python to compute both denominators, set-union unique coverage, and `min–max` identically across all tables & profiles. |
| **Missing documentary proof** | Missing DOI/ISBN (`4.7`), missing higher-studies admission proof (`4.6`), missing signed lab register (`7.1`), unreadable blurred scan. | Soft Gate sets `proof_verified = FALSE` + `missing_proof_note`, queues in Tab 2 Review, and surfaces honest `[PROOF MISSING]` markers in Pillar 3. |

---

## 2. Failure & Conflict Triage Flow (`Soft Gate` + `Option A`)

```mermaid
flowchart TD
    OUT["Pillar 2 Extraction Output"] --> Q1{"Confidence >= 0.85\n& Deterministic Checks Pass?"}
    Q1 -->|"No"| REV["Queue in Tab 2 Needs Review\n(Low-conf column map / parse issue)"]
    Q1 -->|"Yes"| Q2{"Cross-File Conflict or\nExclusivity Violation?"}
    Q2 -->|"Yes"| CONF["Log in Postgres conflicts table\nSoft Gate picks highest trust_tier\n(Official PDF/ERP > Dept Excel > Doc)\n+ Visible Warning Badge"]
    Q2 -->|"No"| Q3{"AI_INFERRED Taxonomy Tag\nor Missing Proof?"}
    Q3 -->|"Yes"| FLAG["Save with Status = NEEDS_REVIEW\nUsable by Pillar 3 with explicit flag"]
    Q3 -->|"No"| OK["Status = AUTO_CONFIRMED\nReady for Pillar 3"]

    REV --> P3["Pillar 3 Draft Generation (Soft Gate)"]
    CONF --> P3
    FLAG --> P3
    OK --> P3
```

---

## 3. Lecture 17 & 18 AI Evaluation Architecture (All 3 Pillars)

To ensure Pillar 2 and Pillar 3 achieve the same objective reliability as Pillar 1, every pillar is evaluated with a **Golden Dataset + Execution Traces + 2-Layer Scoring Pipeline**:

```mermaid
flowchart LR
    GD["Golden Eval Dataset\n(Normal, Edge, Out-of-Scope,\nAdversarial Cases +\nReal Faculty SAR Ground Truth)"] --> RUN["Run Agent Pipeline\nCollect Output +\nToolTracker Execution Traces"]
    RUN --> DET["Layer 1: Deterministic Code Checks\n(Fast, Binary Pass/Fail, 0 LLM Cost)\n• Correct sheet/section routing\n• Correct tools & arguments called\n• Exact Python counts & formula results\n• 100% provenance & citation validity\n• Zero leaked example numbers"]
    DET --> JDG["Layer 2: 5-Metric LLM-as-a-Judge\n(1-5 Rubric Scale, Pass >= 4/5)\n1. Relevance\n2. Correctness\n3. Faithfulness\n4. Helpfulness\n5. Hallucination-Free"]
    JDG --> SCR["Final Pass/Fail Gate\n(Layer 1 AND Layer 2 Must Pass)\n-> HTML Human Eval Scorecard"]
```

### Pillar-Specific Golden Checks

| Pillar | Layer 1 Deterministic Checks (Code) | Layer 2 Qualitative Checks (LLM Judge, 1–5) |
|---|---|---|
| **Pillar 1 (Templates)** | Valid schema, all printed tables captured, all worked examples pass Python `simpleeval`, all formula inputs declared, verbatim quotes verified. | Semantic completeness of `intent_summary`, `expected_evidence_artifacts`, and `mandatory_dimensions`. |
| **Pillar 2 (Sources)** | Exact sheet-to-section routing, expected `entities` count (after deduplication), exact exclusion filtering (e.g., TFWS excluded), exact `17-SDG` counts & dual denominators, 100% `source_record_ids` provenance, conflicts detected on synthetic contradictory pairs. | Column-mapping semantic correctness, `AI_INFERRED` SDG/PO justification quality (no generic spam), narrative chunk relevance. |
| **Pillar 3 (Drafts)** | Every number in prose matches Postgres `facts`/`computed_values`, every `[Source]` citation exists, zero `reference_examples` numbers leaked, every empty `data_slot` marked `[MISSING]`. | Relevance, Correctness, Faithfulness, Helpfulness, Hallucination-Free (all ≥ 4/5) + comparison against real faculty SAR drafts in `Criteria-4/`. |

---

## 4. End-to-End Validation Plan: 2 Contrasting Proof Slices

Before widening to all 115 NBA sections (and then testing a **NAAC** template PDF), we will prove the upgraded Pillar 1 + Bridge + Pillar 2 end-to-end on **2 completely different real-data slices** to confirm zero hardcoding:

1. **Proof Slice 1 — Multi-Sheet Numeric & Multi-Year Entity Resolution (`Criteria-5/` -> Sections `5.1`, `5.5` & `6.x`):**
   - **Real Inputs:** `Faculty Details.xlsx` (13 yearly tabs + `Sheet13` + `Dr.Nupur Giri` vs `Dr. Nupur Giri`) and `Faculty Activities 2026-27.xlsx` (18 tabs spanning Criterion 6 + banner rows + typos).
   - **Proves:** Per-sheet routing across criteria, banner metadata extraction, multi-year entity deduplication, `data_slots` SQL gap detection, and Option-A confidence triage in Tab 2.
2. **Proof Slice 2 — Messy Batch Pool (`Criteria-4/`) + Multi-Label Taxonomy Matrix (`Criterion 2.7` SDG / PO–PSO):**
   - **Real Inputs:** Representative `Criteria-4/` legacy `.xls` + `.xlsx` batch/merit/API files (testing `.xls`, side-by-side tables, duplicates, hyperlinks, cohort filtering) **plus** a Criterion 2 activity dataset matching the exact structure of the 3 VESIT manual draft screenshots (`Criteria-2-8.jpeg`, `Criteria-2_2.jpeg`, `Criteria-2-1.jpeg`).
   - **Proves:** Messy format resilience, `entities + entity_tags` many-to-many auto-mapping (`INSTITUTE_EXPLICIT` + `AI_INFERRED`), and exact Python computation of dual-denominator percentages, set-union unique coverage (`17/17`), and `avg (min–max)`.
