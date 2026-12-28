# 06 — Real Faculty PinPoints (Pain Points) Summary (All 9 Criteria)

> **Source:** Downloaded from shared Drive folder `PinPoints` (`1KLocyXyCGMTlM1KOPrphx5n0q05iuHLN`) into `real_samples/pinpoints/` (4 Google Docs exported to `.md`, 9 `.ogg` audio voice notes transcribed, 3 `.jpeg` screenshots).  
> **Purpose:** Ground Pillar 2 (Source Ingestion & Entity/Fact Ledger) and Pillar 3 (Drafting & Critic) in the **exact real-world pain points** reported by faculty members testing Niriksha.

---

## Criterion-by-Criterion Faculty Pain Points

### Criterion 1 — Vision, Mission & Program Educational Objectives (`Criteria-1.ogg`)
- Collecting **CO–PO mapping** from every subject teacher is fragmented and difficult.
- Vision/Mission building requires gathering IQAC inputs, approval records, and **impact analysis** of the overall process.
- **Impact analysis of Self-Learning Topics** is hard to assemble.

### Criterion 2 — Program Curriculum & Teaching–Learning Processes (`Criteria-2-1.ogg` to `2-7.ogg`)
- **2.1 / 2.7 (Case Studies, Real-World Examples, Macro/Capstone Projects, Hackathons, Cells, Competitions):**
  - Faculty do **not** fill in **CO/PSO mapping** for case studies & real-world examples.
  - Faculty do **not** fill in **17 UN SDG mappings** for macro/capstone projects, hackathons, student cells, and competitions — yet they must produce a consolidated **P11 SDG summary analysis** across all activities.
- **2.2 (Slow Learners & Advanced Learners):**
  - Slow learner lists come from the exam team, remedial lecture records are incomplete/scattered.
  - Advanced learners require a **batch-wise consolidated student portfolio** merging academic performance + co-curricular/extra activities per student.
- **2.3 (Internships):**
  - Every internship (including **Paid Internships**, tracked separately in 2026–27) needs **PO & PSO mapping**.
- **2.4 (Impact Analysis):**
  - Overall Criterion 2 impact analysis has not been performed yet.
- **2.5 (ICT Tools Used by Faculty):**
  - Teachers do not append into one master sheet; coordinator must chase every faculty member to build a **year-wise consolidated summary**.
- **2.6 / 2.7 (SWAYAM / MOOC / NPTEL Certifications):**
  - Certifications also require **PO & PSO mapping**, which is currently missing.

### Criterion 3 — Course Outcomes & Program Outcomes (`Criteria-3.md`)
- **3-Year Course Continuity vs Syllabus Revisions:** NEP & Autonomy frequently introduce, rename, or replace courses, making 3-year trend & corrective-action tracking hard.
- **Meaningful Gap Analysis:** Identifying root causes of low attainment and subject-specific corrective actions needs granular faculty input.
- **Assessment Weightage Justification:** Fixing Direct:Indirect (80:20) and individual indirect tool weightages + survey-to-PO/PSO mapping needs clear justification.
- **Coordinator Turnover Continuity:** When faculty/coordinators change, past records and reasoning are lost.

### Criterion 4 — Students' Performance (`Criteria 4 & 8.md`)
- **4.1 (Enrolment Ratio):** Accurately separating **Migration, Supernumerary (TFWS, J&K), Lateral Entry (DSE)**, and **batch-specific sanctioned intake changes**.
- **4.2–4.5 (Success Rate & API):** **Student-level, batch-locked reconciliation** across 3 years: backlogs, lateral entry, dropouts, migration, delayed graduation, Term Not Granted (TNG), appeared vs passed — strictly scoped to the corresponding batch.
- **4.6 (Placement, Higher Studies & Entrepreneurship):**
  - Multiple job offers for **1 student = count ONCE** (deduplicate by student!).
  - **Exclude internship offers** from placement counts.
  - **Higher studies** only with valid admission proof.
  - **Idea/prototype ≠ established entrepreneurial venture**.
  - **No double-counting** a student across Placement, Higher Studies, and Entrepreneurship.
  - Reconcile total count against the final-year cohort.
- **4.7 (Professional Activities & Publications):**
  - Events scattered across clubs, chapters, and faculty coordinators.
  - Missing **DOI/ISBN** & lack of proof traceability.
  - Separate **Student vs Faculty** publications; separate **Journal vs Conference**; distinguish **Published vs Accepted**; avoid **duplicate paper counting**; verify year and department attribution.

### Criterion 5 — Faculty Information & Contributions (`Criteria 5 and 6.md`)
- Collecting & maintaining appointment letters, experience letters, qualification certificates, and faculty activity proofs (FDPs/STTPs attended/conducted, SWAYAM/NPTEL, certifications).
- **Faculty Retention:** Requires multi-year tracking of joining and resignation dates per faculty member.
- **SFR Student Count Rule:** Must include all years (FE/SE/TE/BE) while **excluding supernumerary (TFWS, J&K, etc.) students**.

### Criterion 6 — Research, Consultancy & Development (`Criteria 5 and 6.md`)
- Clear separation between **Research Projects vs Consultancy Projects** with **zero overlap / double counting**.
- Year-wise consolidation & proof verification for **Publications and Patents**.

### Criterion 7 — Facilities & Technical Support (`Criteria-7.md`)
- **7.1 vs 7.5 Lab Exclusivity:** Project Labs, Research Labs, and CoE/Makers Lab listed in `7.5` **must be distinct** from `7.1` labs.
- Required records: signed lab registers (2024–25, 2025–26), stock registers, preventive/corrective maintenance logs (PC formatting, hardware checklist), software licenses, safety measures (circuit breakers, firewall, antivirus), and timetable entries showing Honours/Research & Makers Lab utilization.

### Criterion 8 — Continuous Improvement (`Criteria 4 & 8.md`)
- Proving **measurable improvement** from actions (not just listing remedial activities).
- Tracing PO/PSO gaps → contributing courses/activities → verified outcomes.
- **Cross-criterion consistency** across Criteria 3, 4, and 8 (and avoiding duplicate publications / inconsistent batch metrics).

### Criterion 9 — Governance, Institutional Support & Financial Resources (`Criteria-9.ogg`)
- Institute-level items are centrally governed; departments currently prepare **Mentor–Mentee**, **Budget**, and **Governance** files per department (reinforcing strict **Institute vs Department RBAC scoping**).

---

## Direct Architectural Impact on Pillar 2 (Framework-Agnostic Capabilities Required)

Notice that **every single faculty pain point above maps to just 6 reusable, framework-agnostic capabilities in Pillar 2** (zero NBA hardcoding needed):

1. **Entity Resolution & Deduplication Engine (`entities` table):**
   - Deduplicates a student with 3 placement offers (`4.6`), prevents double-counting across Placement/Higher Studies/Entrepreneurship (`4.6`), deduplicates the same paper/faculty across files (`4.7`, `5.x`), tracks faculty across joining/resignation years (`5.5`), and links renamed courses across syllabus revisions (`3.x`).
2. **Batch / Time-Clock & Filter Rule Engine (Python/Pandas from Pillar 1 rules):**
   - Filters out supernumerary (TFWS/J&K) students, internship offers, accepted-but-unpublished papers, or out-of-window years (`2011–2021` historical sheets) strictly using Pillar 1's `scope_and_exclusion_rules` + `EngagementContext` clocks (`CAY`, `LYG`, `CFY`).
3. **Cross-Section Exclusivity & Consistency Validator (Bridge Critic):**
   - Enforces mutual exclusion rules declared in Pillar 1 (Research vs Consultancy in `6.x`, Lab `7.1` vs `7.5`, Placement vs Higher Studies vs Entrepreneurship in `4.6`, and Criteria `3 / 4 / 8` numeric consistency).
4. **Universal Post-Extraction Taxonomy Mapper (`entities → entity_tags`):**
   - Not just **17 UN SDGs**! Automatically maps activities/courses/internships/SWAYAM certs/case studies to **ANY framework taxonomy** (`UN_SDG`, `PO_PSO`, `CO_PO`, `WK1_WK9`, NAAC Cross-Cutting Issues) — preserving `INSTITUTE_EXPLICIT` tags and generating justified `AI_INFERRED` tags when missing!
5. **Multi-File Consolidation & Messy Format Handling (Stage 0):**
   - Handles `.xlsx`, legacy `.xls`, `.pdf`, `.docx`, scans, duplicate `(1)` / `Copy of` files, lock files (`.~lock.*`), and scattered per-teacher/per-club sheets merged by `academic_year` + `department`.
6. **Evidence Completeness & Proof Linker (`data_slots` + Provenance):**
   - Flags missing proofs explicitly (missing DOI/ISBN, missing higher-studies admission letter, missing signed lab register, missing faculty experience certificate) via the **Soft Gate** instead of silently counting unverified claims.
