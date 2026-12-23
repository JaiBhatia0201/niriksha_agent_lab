# 03 — Sandbox Progress Log

## Completed
- [x] Audited `EkamVistar_Niriksha` codebase and all 62 pages of real NBA SAR PDF (`2-SAR-UG-EG-T1_1 August 2024...pdf`).
- [x] Created isolated sandbox `D:\Jai\Projects\EKAMVISTAR\niriksha_agent_lab` + `AGENTS.md` + Stage 1 micro-demo.
- [x] Approved & finalized Pillar 1 Design Spec (v2.1) and Build Plan (v2.1) for RunPod **`muse-glimmer-1.5-30b`** (Vision, 262K ctx, 32K out, 300s timeout, concurrency = 3).
- [x] Implemented complete, atomic Pillar 1 codebase in `src/`:
  - `src/config.py` & `src/contracts/{common,section,eligibility,traces,wires}.py`
  - `src/gateway/runpod_client.py` (`RunPodVisionToolGateway` with vision + native `tools[]` -> JSON ReAct fallback)
  - `src/tools/{math_sandbox,quote_verifier,workbench}.py` (`simpleeval`, line-wrap quote verifier, 7-Tool Workbench + `ToolTracker`)
  - `src/perception/pdf_cache.py` (`PyMuPDF` + caption-anchored borderless table regions + lazy `Docling` + PNG cropper)
  - `src/agents/{scout,section_react_agent,critic_harness,loop_graph,global_linker}.py` (Scout, Inner ReAct Agent, Deterministic+Multimodal Critic, LangGraph Dual-Loop with SHA-256 checkpoints, Variable Graph Linker)
  - `src/storage/triple_store.py` & `src/adapters/niriksha_v2_adapter.py` (Vault + async SQLite + Local Qdrant + Niriksha V2 schema adapter)
  - `src/evals/{golden_schema,deterministic_checks,llm_judge,runner}.py` + `tests/fixtures/{golden_dataset_nba.json,make_companion_pq_pdf.py}`
  - `src/api.py`, `src/ui/gateway_studio.html`, `src/pipeline.py`, `src/cli.py` (Split-pane Document Gateway Studio UI on `http://127.0.0.1:8090`)

- [x] Switched live runtime stores (`src/api.py`, `src/cli.py`, `src/pipeline.py`) from `deterministic_hash_embedding` to real `BAAI/bge-base-en-v1.5` (`fastembed` 768-dim) while keeping offline unit tests fast on hash fallback.
- [x] Added `python -m src.cli reindex --framework <FW_CODE>` (0 LLM calls) and re-embedded all 114 NBA GAPC V4.0 sections + 3 pre-qualifier gates into Docker Qdrant (`agent_lab_template_vectors`, `agent_lab_prequal_vectors`) & Docker Postgres (`agent_lab_db`).
- [x] Verified live semantic search in `agent_lab_template_vectors` using synonym-only queries (`"course exit survey..."` -> `#1 9.3.1`, `"final year major engineering project..."` -> `#1 2.2 Capstone Project`).
- [x] Audited full 62-page NBA GAPC V4.0 extraction and applied framework-agnostic Pillar 1 fixes:
  - `src/contracts/section.py`: Added `ReferenceExample` (`reference_examples` on `SectionRequirementContract`) + `formula_target` on `WorkedExampleTest`.
  - `src/agents/critic_harness.py`: Fixed multi-formula worked-example validator to match each example to its own formula (by `formula_target` or AST variable subset).
  - `src/agents/loop_graph.py`: Added best-attempt retention so a failed Round 3 never overwrites a better Round 1/2 extraction; bumped `CHECKPOINT_SCHEMA_VERSION` to `"2.2"`.
  - `src/agents/scout.py`: Rejected decimal-output bogus codes (`96.67`) & full-PDF `PAGE_1`; promoted Criterion/Unit intro tables (`4` Tables 4A–4C, `5` Table 5A) to `FILLABLE_SECTION`; generalized Annexures/Appendix/Glossary/Schedule (`ANNEXURE_I`, `ANNEXURE_II`, `ANNEXURE_III`, 20K char limit) + fillable `DECLARATION`; added multiline marks lookahead (reduced missing marks from 13 -> 1) and `is_container_parent` flag.
  - `src/agents/section_react_agent.py`: Coerced `reference_examples` + LLM `marks` fallback + added merged-header, exact `>=`/`>` operator, and container-parent rules.
  - Full regression suite: **24 passed** (`tests/test_loop_engineering_graph.py` + all suites).

## In Progress
- [ ] User reviewing Pillar 1 outputs & Qdrant semantic vectors before starting Pillar 2 & 3 architecture design.

## Up Next
- [ ] Test colleague's NAAC PDF when received to confirm multi-framework zero-hardcoding.
- [ ] Design **Pillar 2 (Single-Pool Source Ingestion + RBAC-Scoped Fact Ledger + Criterion 2 17-SDG Matrix)** and **Pillar 3 (Verified Draft Generation)**.
