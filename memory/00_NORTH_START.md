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
2. **Respect Original Niriksha Infrastructure Contracts (UPDATED APPROVED RUNPOD SPECS):**
   - **Approved RunPod Model (Allowed in BOTH Sandbox and Production!):**
     - `LLM_MODEL = "muse-glimmer-1.5-30b"`
     - `RUNPOD_CONTEXT_WINDOW = 262144` (256K tokens!)
     - `RUNPOD_SAFE_PROMPT_CHARS = 90000` (~25K–30K safe prompt tokens per call)
     - `RUNPOD_DEFAULT_MAX_TOKENS = 32768` / `RUNPOD_HARD_CAP_MAX_TOKENS = 32768` (32K output tokens)
     - `RUNPOD_MAX_CONCURRENT_REQUESTS = 3` (`asyncio.Semaphore(3)`)
     - `RUNPOD_TIMEOUT_SECONDS = 90` (90-second HTTP timeout — keep per-call output bounded to ~2K–6K tokens so 30B generation never hits the 90s timeout under 3x concurrency, and auto-probe whether `muse-glimmer-1.5-30b` supports `image_url` vision inputs vs. text-only).
   - **Storage Adapters:** Keep core agent logic storage-agnostic (JSON/SQLite in sandbox) behind clean Python interfaces so it plugs straight into Niriksha's **Triple Store** (Canonical JSON Vault + PostgreSQL `AuditTemplate`/`TemplateField`/`ExtractedSourceRecord` + Qdrant `template_field_vectors`/`source_passage_vectors`).
   - **Safe Rollout:** Integrate back behind feature flags (extending `USE_AGENT_MESH` pattern) one pillar at a time.
