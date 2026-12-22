# 00 — North Star & Integration Ground Rules

## 1. Ultimate Project Goal
Build a **framework-agnostic, reliable Agentic AI engine** for **Niriksha** where:
1. **Automatic Template Understanding (Pillar 1):** Drop *any* accreditation manual/template PDF (NBA, NAAC, NIRF, ABET, etc.) and accurately extract **both**:
   - **Semantic Intent & Key Required Values:** What each section actually asks for, what timeframe/grain applies, and what variables it defines or borrows across sections.
   - **Exact Structural & Math Blueprint:** Complex tables (merged multi-row headers, fixed vs. repeating rows, footer rows, multi-page split tables) and exact calculation formulas.
2. **Single-Pool Source Sensemaking (Pillar 2):** An institute dumps all raw files (messy Excel workbooks, scanned PDFs, Word docs, CSV exports) into **one single unstructured pool**. The system parses them reliably and understands *what each document actually is*, cataloging verified facts, entities, and academic years.
3. **Contract-Driven Draft Generation (Pillar 3):** Synthesize the full accreditation draft strictly governed by the extracted Template Contract and grounded 100% in the Single-Pool Source Inventory — zero hallucinated numbers, zero wrong-section table dumps, zero duplicate table filler.

---

## 2. Root Pain Points Identified in Original `EkamVistar_Niriksha`
1. **Mostly Fixed Pipelines, Not True Agentic Loops:**
   - `ai_service/app/agents/mesh.py` runs a straight 1-way conveyor belt (`Planner -> Normalizer -> Calculator -> Matrix -> Drafter -> Verifier -> END`). When `Verifier` finds errors, it marks `DRAFT` and stops instead of routing back to self-fix.
   - `ai_service/app/services/pipelines/langgraph_source.py` uses LangGraph as a hardcoded `if/else` file-type router + 3x regex normalizer, without semantic document understanding or dynamic tool selection.
2. **Template Extraction Fragility & NBA-Specific Crutches:**
   - Relies on deterministic regex/layout heuristics (`ai_service/app/frameworks/engine.py`), one-shot LLM structuring (`table_structurer.py`), and manual overrides (`booklet_cards.json`, `nba.yaml`, `c1_table_columns.py`).
   - Complex merged tables, multi-page split tables, and prose/footnote-embedded formulas silently degrade — corrupting everything downstream.
3. **Single-Pool RAG Blindness:**
   - Pure vector similarity fails when 100+ college files all share words like *"Course"*, *"Assessment"*, *"Students"*, and *"2023-24"*, causing misrouted tables (e.g., Capstone Projects landing in 2.7 instead of 2.2) or repeated fallback tables.

---

## 3. Non-Negotiable Architecture & Integration Constraints
Because everything built in `niriksha_agent_lab` will eventually integrate surgically back into `EkamVistar_Niriksha/ai_service`:
1. **Agentic Decisions, Deterministic Math:** Agents reason, search, choose tools, and verify — **Python tools do all arithmetic**. Never let an LLM compute ratios or sums in prose.
2. **Respect Original Niriksha Infrastructure Contracts (CRITICAL: RUNPOD-ONLY IN PRODUCTION):**
   - **Production LLM Constraint:** Senior directive in production Niriksha is **RunPod `Qwen/Qwen3-VL-8B-Instruct` ONLY** (do NOT rely on Gemini being available in production unless explicitly approved later).
   - **Hard Physics Envelope (`RunPodBudgetGuard` enforced in Sandbox from Day 1):**
     - Context window `<= 8,192` tokens (`input <= 5,500`, `output <= 900` — comfortably below RunPod's `1,024` output cap so JSON never truncates).
     - Max `1` cropped/resized PNG (`<= 1024px` long edge) per vision micro-turn.
     - Explicit LangGraph Python tool routing + compact JSON schemas (no reliance on multi-tool OpenAI `tools=[...]` function-calling loops).
     - Concurrency `<= 2` (`asyncio.Semaphore(2)`).
   - **Sandbox Free Models:** Use free-tier APIs (Google AI Studio Free `gemini-2.5-flash`, OpenRouter Free `Qwen-VL`, Groq Free, or local Ollama) **clamped inside `RunPodBudgetGuard`** so porting back to `DualLLMGateway.call_runpod_qwen` in Stage 4 is 100% friction-free.
   - **Storage Adapters:** Keep core agent logic storage-agnostic (JSON/SQLite in sandbox) behind clean Python interfaces so it plugs straight into Niriksha's **Triple Store** (Canonical JSON Vault + PostgreSQL `AuditTemplate`/`TemplateField`/`ExtractedSourceRecord` + Qdrant `template_field_vectors`/`source_passage_vectors`).
   - **Safe Rollout:** Integrate back behind feature flags (extending `USE_AGENT_MESH` pattern) one pillar at a time.
