# AGENTS.md — `niriksha_agent_lab` Working Rules

This repository is the **isolated clean-room Agentic AI sandbox** for **EkamVistar Niriksha**.

## 1. Mission
Build and verify a **framework-agnostic, Loop-Engineered (`Act → Observe → Decide → Repeat`)** accreditation ingestion engine (Template PDFs + Pre-Qualifier gates) before integrating surgically back into `EkamVistar_Niriksha/ai_service`.

## 2. Hard Rules (Never Violate)
1. **Strict Sandbox Isolation:** Never touch `EkamVistar_Niriksha`'s live PostgreSQL, Qdrant, or frontend code from this repo. All sandbox data lives in `sandbox_data/` (gitignored).
2. **Approved Model Spec (`.env`):**
   - `LLM_MODEL = "muse-glimmer-1.5-30b"` (Multimodal Vision + 262,144 context + 32,768 max output + concurrency = 3 + 300s timeout).
   - Never hardcode API keys or endpoint secrets in source files or tests.
3. **Zero Framework Hardcoding:** No NBA-specific regexes, YAML profiles, or `booklet_cards.json` overrides inside `src/`. Framework specifics live only in `tests/` fixtures and golden datasets.
4. **Agentic Reasoning, Deterministic Math & Grounding:**
   - LLMs never perform arithmetic — compile expressions into `simpleeval` ASTs (`src/tools/math_sandbox.py`).
   - Every `EligibilityGateRule` requires a verbatim quote verified on a real PDF page (`src/tools/quote_verifier.py`).
   - Never silently mark failed Critic checks as `"VERIFIED"`. Use `"NEEDS_HUMAN_REVIEW"` with explicit issues.
5. **Trace Everything (Lecture 18):** Every tool call and Critic retry must be recorded in `SectionExecutionTrace` so humans and automated evals can audit *how* a result was produced.

## 3. Code Style & Atomicity
- Keep each module focused on **one clear responsibility** (contracts, gateway, tools, perception, agents, storage, adapter, evals, API/UI).
- Prefer small, typed, human-readable functions with Pydantic v2 contracts at every boundary.
- Write focused unit tests for every non-trivial branch, parser, loop, or guard.

## 4. Key Commands
```powershell
# Run offline unit & perception test suite
.\.venv\Scripts\pytest -v

# Start the Sandbox Document Gateway Studio UI (http://localhost:8090)
.\.venv\Scripts\python -m src.cli serve

# Run CLI ingestion / evaluation
.\.venv\Scripts\python -m src.cli ingest real_samples\templates\2-SAR-UG-EG-T1_1 August 2024_revised_Format_20240801144723 (2) (1).pdf --pages 6,14,35
.\.venv\Scripts\python -m src.cli eval --framework NBA_TIER1_UG_2024
```
