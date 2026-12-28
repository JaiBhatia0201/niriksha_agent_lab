# Niriksha Agent Lab — Software Engineering Documentation

> **Project:** Next-Generation Agentic AI Accreditation Engine (`niriksha_agent_lab` clean-room sandbox -> production integration into `EkamVistar_Niriksha`)  
> **Scope:** Framework-Agnostic Accreditation Automation (**NBA, NAAC, NIRF, ABET, and custom frameworks**)  
> **Status Convention:** Throughout this suite, **Implemented** denotes live, tested Pillar 1 v1 code in `src/`; **Target Architecture** denotes the approved Pillar 1 hardening, Shared Bridge, Pillar 2, and Pillar 3 designs.

---

## Quick Reading Guide (By Role)

| If you are a... | Start here | Then read |
|---|---|---|
| **Senior Lead / Architect** | [01_SYSTEM_ARCHITECTURE.md](./01_SYSTEM_ARCHITECTURE.md) | [06_ARCHITECTURE_DECISION_RECORDS.md](./06_ARCHITECTURE_DECISION_RECORDS.md), [02_HIGH_LEVEL_DESIGN.md](./02_HIGH_LEVEL_DESIGN.md) |
| **Backend / Database Engineer** | [03_DATA_AND_BRIDGE_SCHEMA_LLD.md](./03_DATA_AND_BRIDGE_SCHEMA_LLD.md) | [02_HIGH_LEVEL_DESIGN.md](./02_HIGH_LEVEL_DESIGN.md), [04_AGENT_LOOP_AND_TOOLS_LLD.md](./04_AGENT_LOOP_AND_TOOLS_LLD.md) |
| **AI / Agent Engineer** | [04_AGENT_LOOP_AND_TOOLS_LLD.md](./04_AGENT_LOOP_AND_TOOLS_LLD.md) | [05_EDGE_CASES_RELIABILITY_AND_EVALS.md](./05_EDGE_CASES_RELIABILITY_AND_EVALS.md), [01_SYSTEM_ARCHITECTURE.md](./01_SYSTEM_ARCHITECTURE.md) |
| **QA / Domain Coordinator** | [05_EDGE_CASES_RELIABILITY_AND_EVALS.md](./05_EDGE_CASES_RELIABILITY_AND_EVALS.md) | [02_HIGH_LEVEL_DESIGN.md](./02_HIGH_LEVEL_DESIGN.md) |

---

## System Overview Map

```mermaid
flowchart LR
    T["Accreditation Manual PDF\n(NBA / NAAC / NIRF)"] --> P1["Pillar 1\nTemplate & Pre-Qualifier\nIngestion Agent"]
    P1 --> BR["Shared Bridge\n(Verified Truth & Honesty Layer)\nPostgres data_slots + facts\n+ BAAI Qdrant Search"]
    S["Institute Source Pool\n(Excel, XLS, ODS, PDF,\nScans, DOCX)"] --> P2["Pillar 2\nSingle-Pool Source &\nEntity/Fact Agent"]
    P2 --> BR
    BR --> P3["Pillar 3\nVerified Draft Generation\n& Compliance Agent"]
    P3 --> D["Audit-Ready SAR / SSR\nTables + Math + Cited Prose\n+ Gap & Conflict Report"]
```

---

## Document Index

1. **[01_SYSTEM_ARCHITECTURE.md](./01_SYSTEM_ARCHITECTURE.md)** — End-to-end 3-pillar architecture, lessons from original Niriksha, infrastructure & storage topology, and RBAC / multi-tenant isolation.
2. **[02_HIGH_LEVEL_DESIGN.md](./02_HIGH_LEVEL_DESIGN.md)** — High-Level Design (HLD) of Pillar 1 hardening, the 8 institutional source archetypes, 4 universal accreditation patterns, Pillar 2's 5-stage pipeline, generic taxonomy/SDG enrichment, and Pillar 3's consumption model.
3. **[03_DATA_AND_BRIDGE_SCHEMA_LLD.md](./03_DATA_AND_BRIDGE_SCHEMA_LLD.md)** — Low-Level Design (LLD) of the relational Postgres schema (`data_slots`, `entities`, `entity_tags`, `facts`, `conflicts`), Qdrant collections & RBAC pre-filters, canonical SQL queries, and provenance lineage.
4. **[04_AGENT_LOOP_AND_TOOLS_LLD.md](./04_AGENT_LOOP_AND_TOOLS_LLD.md)** — Low-Level Design (LLD) of the nested `LangGraph` Dual-Loop (`Act -> Observe -> Decide -> Repeat`), autonomous tool sandboxes, deterministic & multimodal Critic gates, incremental `file_sha256` invalidation, FastAPI endpoints, and Studio UI Tabs 1–3.
5. **[05_EDGE_CASES_RELIABILITY_AND_EVALS.md](./05_EDGE_CASES_RELIABILITY_AND_EVALS.md)** — Real-world messy source edge cases (grounded in 244 real faculty files, 9 criteria `PinPoints`, and manual draft exhibits), failure handling, Lecture 17/18 AI Evals, and end-to-end proof slices.
6. **[06_ARCHITECTURE_DECISION_RECORDS.md](./06_ARCHITECTURE_DECISION_RECORDS.md)** — Architecture Decision Records (ADRs) documenting every key technical trade-off and rationale.
