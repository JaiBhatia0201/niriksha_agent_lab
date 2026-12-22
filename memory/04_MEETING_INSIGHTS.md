# 04 — Stakeholder Meeting Insights (Priya Ma'am & Latish — 2026-12-22)

## 1. Confirmed Canonical Standard
- Confirmed **NBA GAPC V4.0** (`real_samples/templates/2-SAR-UG-EG-T1_1 August 2024...pdf`) is the exact latest official template to follow.

## 2. High-Priority Domain Feature: Criterion 2 Cross-Factor SDG Matrix (17 SDGs × Factors)
- Every Criterion 2 sub-section (`2.1`–`2.8`: Seminars, Micro-Projects, Case Studies, Real-Life Examples, Industrial Training/Internships, Capstone Projects) has institutional Excel sheets with student/course activities mapped to some of the **17 UN SDGs**.
- Colleges struggle to produce a consolidated **SDG Achievement Matrix** as proof:
  - **Rows:** `SDG 1` through `SDG 17`
  - **Columns:** Criterion 2 factors (`Capstone Projects`, `Micro-Projects`, `Case Studies`, `Real-Time Examples`, `Industrial Training`, `Seminars`)
  - **Values:** Percentage / attainment of each SDG achieved through each factor, backed by source rows.
- **Impact on Pillar 1:** Template extraction should capture *implicit/derived synthesis proof tables* mentioned in narrative guidelines (not just blank grids printed in the PDF), plus accurate `scope` (`INSTITUTION` vs `DEPARTMENT` vs `PROGRAM`).
- **Impact on Pillar 2 & 3:** Source agent ingests Priya Ma'am's real sample Excels (C1, C2, C4, C5 in pinned Google Drive) and Python computes the 17×Factors SDG matrix deterministically.

## 3. Institute-Level vs. Department-Level Scope Ground Truth
- Priya Ma'am will share a Google Doc mapping each criterion number to `Institute Level` vs `Department Level`. Use this directly as a Golden Eval check for Pillar 1's `SectionRequirementContract.scope`.

## 4. Architectural & Team Strategy Notes (Latish)
- **Pillar 1 (Templates):** No RBAC restriction needed. Keep Pillar 1 thorough and rock-solid first before touching Pillars 2 & 3.
- **Pillar 2 & 3 (Sources & Drafting):** Must be **RBAC + Org-Hierarchy scoped** (agent only sees sources & criteria the user's role/unit can access) while still resolving cross-criterion references (e.g., `4.1` referencing `2.3`).
- **Execution Discipline:** Don't rush; stabilize this clean-room agent pipeline first, keep non-pipeline work separate, and merge cleanly once proven.
