# 01 — AI Agent Engineering Learning Notes (Anchored in Niriksha)

## Stage 1: How Reliable AI Agents Actually Work

### 1. The Spectrum: Script vs. LLM Pipeline vs. Reliable Agent
- **Level 0 — Deterministic Script:** Code follows fixed rules (`regex`, `y <= tbl_top + 15`). Fast & predictable, but shatters on unexpected formats. *(Example in Niriksha: `frameworks/engine.py`, `calculator_agent.py`)*.
- **Level 1 — Fixed LLM Pipeline (Workflow):** Code runs steps `A -> B -> C` where one step calls an LLM once and hopes for the best. *(Example in Niriksha today: `agents/mesh.py` where only `Drafter` calls LLM once, then `Verifier` stops)*.
- **Level 2 — True Agentic Loop (Controlled Autonomy):** Given a **Goal** and **Success Criteria**, the system can **Observe -> Decide/Call Tool -> Evaluate Result -> Loop Back & Self-Correct** until verified (or hit a hard stop limit and escalate cleanly).

> **Golden Rule of Production Agents:** Do NOT make everything an open-ended agent! Use **Deterministic Python** for math/hashing/DB writes, **Workflows** for fixed outer stages, and **Bounded Agent Loops** where human-like judgment, recovery, and verification are needed.

---

### 2. The 6 Building Blocks of Any Production Agent
Every reliable agent we build in `niriksha_agent_lab` is made of just 6 pieces:

1. **Typed State (`Pydantic` / `TypedDict`):**
   - The shared "clipboard" passed from step to step (like `AuditSectionState` and `SourceProcessingState` already in Niriksha, upgraded with `attempt_count`, `critic_feedback`, and `evidence_gaps`).
2. **Tools (Deterministic Hands & Eyes):**
   - Small, rock-solid Python functions the LLM can *choose* to call: e.g., `crop_pdf_region(page, bbox)`, `inspect_excel_grid(sheet, rows)`, `run_formula_sandbox(expr, vars)`, `query_source_inventory(filters)`.
3. **Brain / Router (LLM with Tier Discipline):**
   - Matches Niriksha's `DualLLMGateway`:
     - **Fast/Vision Tier (`Qwen3-VL-8B`):** Focused visual crops & short JSON classification (respecting the 8K token limit!).
     - **Reasoning Tier (`Gemini 2.5`):** Planning, complex merged-table reconciliation, semantic source matching, and Critic review.
4. **Structured Output Contract (`Pydantic` Schema):**
   - Agents never communicate internally via loose essays. Every agent emits strict JSON validated by Pydantic before moving forward.
5. **The Critic / Verifier (Separate Verification Step):**
   - Never trust an LLM that says *"I extracted it accurately!"* Pair every **Builder** with a **Verifier** (deterministic Python checks first + targeted visual/rubric LLM check second) that emits specific actionable error messages.
6. **Guardrails & Stop Conditions (Circuit Breakers):**
   - `max_iterations = 3` (prevents infinite token loops).
   - Honest failure state (`NEEDS_HUMAN_REVIEW` or `MISSING_EVIDENCE` with exact diagnostic notes — never silent `"No Data"` hallucinations).

---

### 3. The 3 Core Agent Patterns We Will Actually Use in Niriksha
1. **Generator–Critic (Evaluator-Optimizer) Pattern:**
   - *Used in Pillar 1 (Template Extraction) & Pillar 3 (Drafting).*
   - Builder extracts a complex merged table -> Verifier checks column counts, marks sum, and compares against the page crop -> If mismatch, feeds exact defect back to Builder to fix.
2. **Tool-Choosing ReAct / Adaptive Router Pattern:**
   - *Used in Pillar 2 (Single-Pool Source Extraction).*
   - Agent previews a messy workbook -> Picks `unmerge_multi_tier_header` or `split_side_by_side_tables` -> Inspects output -> Re-slices if columns look shifted -> Writes semantic `SourceCard`.
3. **Planner–Worker–Assessor Pattern:**
   - *Used in Pillar 3 (Draft Synthesis).*
   - Planner reads the Section Requirement Contract -> Queries the Single-Pool Source Inventory -> Calls Python Math Sandbox -> Author writes grounded prose -> Assessor checks every number & rubric point.
