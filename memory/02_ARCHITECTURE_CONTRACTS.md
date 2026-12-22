# 02 — Pillar 1 Forensic Audit & Architecture Blueprint

## Part 1: Why Original Niriksha's Template Extraction Struggled (Code Audit)

Audited files in `EkamVistar_Niriksha/ai_service/app/`:
- `services/pipelines/template_extractor.py`, `services/pipelines/template_layout.py`
- `frameworks/engine.py`, `frameworks/builder.py`, `frameworks/adapter.py`, `frameworks/graph.py`, `frameworks/complexity.py`, `frameworks/table_structurer.py`

### 4 Root Architectural Flaws Found in Original Niriksha
1. **Zero Semantic Understanding of What Evidence Is Needed (`adapter.py` lines 130–162):**
   - Base extraction slices headings and boxes via geometry/regex, then emits dummy source requirements: `"expected_doc_types": [f"{fkey}_evidence", "academic_audit_record"]`.
   - Narrative sections (like all of Criterion 2 on Page 14 and Sections 3.1–3.6 on Page 15) never even hit an LLM during template extraction, losing rich parenthetical rubric requirements (e.g., the 10 required dimensions of Capstone Projects in 2.2).
   - Forced developers to hand-author `data/booklet_cards.json` to patch NBA hints manually.
2. **Borderless / Unruled Tables Completely Missed by Geometry (`fitz.find_tables()` = 0):**
   - On the real NBA PDF, `fitz` detects **0 tables** on Page 6 (`Table A9` — 14-column 3-tier faculty matrix), Page 27 (`Tables 4.7.1.1`, `4.7.1.2`, `4.7.2.1`), and Page 29 (`Table 5A` — 15-column master faculty roster!).
3. **Single-Page Tight-Crop Blindness in `graph.py` (`node_structure_complex`):**
   - Only runs if RunPod 8B is online (otherwise silently falls back to dumb extraction while keeping `can_approve = True`), caps total tables (`COMPLEX_TABLE_MAX_TARGETS`), and crops **only a single page's table bbox** — cutting off multi-page tables (e.g., `Table 5.5.1` across Pages 36–37, `Table 9.8.2` across Pages 52–53) and formulas/notes printed above or below the box.
4. **No Self-Verification Against Worked Examples or Global Marks:**
   - Never tests extracted formulas against the worked "Example for Table..." blocks provided inside the manual itself.

---

## Part 2: The 10 Real-World Landmines Found in the 62-Page NBA GAPC V4.0 Template PDF

File analyzed: `real_samples/templates/2-SAR-UG-EG-T1_1 August 2024_revised_Format_20240801144723 (2) (1).pdf` (62 pages).

1. **Worked Example Tables Next to Blank Fillable Tables** (Pages 5, 19, 20, 22, 23, 32–33, 37–38):
   - Must NOT be emitted as fillable fields, **but SHOULD be used by our Critic Agent as unit tests** to verify extracted formulas!
2. **2D Visually-Stacked Fractions Corrupt Raw PDF Text** (Page 35, Section 5.3):
   - Raw PDF text reads `AF1 + AF2*0.6 + AF3*0.4 * 12.5` on one line and `RF1  RF2  RF3` on lower lines, hiding the division bars (`AF1/RF1`, `AF2/RF2`, `AF3/RF3`). Visual crop + Case 1/2 example verification catches this 100% of the time.
3. **Dynamic / Parameterized "Meta-Tables"** (Pages 12, 13, 16, 17, 31, 52):
   - Dynamic columns (`Add columns for PSOs` based on Section 1.3.1).
   - Dynamic row groups (`UG1..UGn`, `PG1..PGm` in `Table 5.1.2` based on Programs & Allied Clusters).
   - Repeating table instances (`1.4.1` & `1.4.2`: 2 core courses x 8 semesters = 16 table instances; `9.8.1`: *"For CFYm1 (Similar table to be prepared for CFYm2 and CFYm3)"*).
4. **Unruled / Invisible-Border Tables** (Pages 6, 27, 29, 53):
   - Must detect tables via **caption + visual layout inspection**, never trusting `fitz.find_tables()` alone.
5. **Typos & Inconsistent Symbols Inside Official Manuals** (Pages 11, 26, 37):
   - Section `1.2.3` prints `Table No. 1.3.3.1`; `Table 4.6.1` prints `P_1, P_2, P-3`; Section `5.5` mixes `RF` and `RDF` in its note.
6. **5 Distinct Fillable Archetypes:**
   - **(a)** Repeating entity table (`Table 5A`), **(b)** Year-banded repeating table with band subtotals + 3-yr grand total (`Table 6.2.4.1`), **(c)** Repeating rows + capped cells + formula footer (`Table 6.1.2.2.1`), **(d)** Transposed fixed-variable matrix (`Table 4A`, `4.1.1`, `4.6.1`), **(e)** Form fields / single-choice checkboxes with conditional notes (Part A).
7. **Non-Linear Rules: Caps, Floors, Piecewise Rubrics & Exclusions:**
   - Floor overrides (`FS = max(FS, N + N2)` in `4.6.1`), lateral entry 10% cap (`5.1`), zero-out rule (`AF1 == 0 and AF2 == 0 -> 0 marks` in `5.3`), step-table rubrics (`SFR`, `Consultancy`, `Seed Money`), and explicit exclusions (*exclude MCA/BCA; no duplicate projects across 6.2.4/6.2.5/6.2.6; no duplicate labs across 7.1/7.2/7.5*).
8. **Cross-Section Variable Dependency Graph & 3 Time Clocks:**
   - 3 clocks in one PDF: Academic (`CAY..CAYm3`), Graduating Cohort (`LYG..LYGm2 = CAYm4..CAYm6`), and Financial (`CFY..CFYm3`).
   - Subtle variable exports/imports: `5.1` defines both `S` (Dept + Allied -> `RF = S/20` in `5.2, 5.3, 5.5`) and `DS` (Dept alone -> `RDF = DS/20` in `6.1.2.2`).
9. **Table-Free Narrative Sections With Deep Rubric Checklists** (Pages 9, 14, 15, 48, 50):
   - Parenthetical guidelines specify 5–10 mandatory sub-topics & required proof types that must become explicit `evidence_checklist` items in the Requirement Contract.
10. **Reference Annexures** (Pages 55–62: `WK1-WK9`, `PO1-PO11`, `Allied Department Clusters`):
    - Must be stored as **Framework Reference Knowledge** (not fillable sections) used during drafting and cluster math.


---

## Part 3: Full Pillar 1 Written Design Document (v2) & Build Plan (v2)
- **Design Spec (v2):** `docs/specs/2026-12-21-pillar1-template-ingestion-design.md`
- **Build Plan (v2):** `docs/plans/2026-12-22-pillar1-template-ingestion-plan.md`
- **Key Architectural Decision:** Engineered as a **Nested Dual-Loop (`Act → Observe → Decide → Repeat`) & Autonomously Tool-Selecting Agentic Engine** on RunPod **`muse-glimmer-1.5-30b` (Vision + 262K Context + 32K Output + 300s Timeout + Concurrency = 3)**, complete with Lecture 18 `ToolTracker` execution traces and a Lecture 17/18 Deterministic + 5-Metric LLM-as-a-Judge Evaluation & Human Scorecard Suite.
