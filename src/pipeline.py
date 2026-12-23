"""High-level Pillar 1 Ingestion & Evaluation Pipeline Orchestrator (used by both Studio UI and CLI)."""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Callable

from src.agents.global_linker import link_and_audit_bundle, merge_companion_into_bundle
from src.agents.loop_graph import run_section_loop_engineered
from src.agents.scout import SectionWindow, build_deterministic_section_windows, run_document_scout
from src.config import SandboxSettings, get_settings
from src.contracts.common import GlobalFrameworkContext, ReferenceKnowledgeBlock
from src.contracts.eligibility import EligibilityGateRule, FrameworkBundleContract
from src.contracts.section import SectionRequirementContract, SemanticEvidenceSpec
from src.contracts.traces import SectionExecutionTrace
from src.gateway.runpod_client import AgentLLMProtocol, RunPodVisionToolGateway
from src.perception.pdf_cache import PerceptionStore
from src.storage.triple_store import SandboxTripleStore


def parse_page_spec(page_spec: str | None, total_pages: int) -> list[int] | None:
    """Parse '6,14,30-35' into sorted valid 1-based page numbers (None means all pages)."""
    if not page_spec or not page_spec.strip():
        return None
    pages: set[int] = set()
    for part in page_spec.split(","):
        token = part.strip()
        if not token:
            continue
        if "-" in token:
            a, _, b = token.partition("-")
            for p in range(int(a), int(b) + 1):
                if 1 <= p <= total_pages:
                    pages.add(p)
        else:
            p = int(token)
            if 1 <= p <= total_pages:
                pages.add(p)
    return sorted(pages) or None


async def ingest_template_pdf(
    *,
    pdf_path: str,
    framework_code: str | None = None,
    page_spec: str | None = None,
    stage0_preview_only: bool = False,
    run_llm_critic: bool = True,
    settings: SandboxSettings | None = None,
    perception_store: PerceptionStore | None = None,
    triple_store: SandboxTripleStore | None = None,
    llm: AgentLLMProtocol | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[FrameworkBundleContract, str]:
    """Run Stage 0 -> Stage 1 Scout -> Stage 2 Loop-Engineered Sections -> Stage 3 Linker & Triple Store."""
    cfg = settings or get_settings()
    data_dir = Path(cfg.SANDBOX_DATA_DIR)
    pstore = perception_store or PerceptionStore(cache_dir=data_dir / "cache")

    def emit(event_type: str, **extra: Any) -> None:
        if on_event is not None:
            on_event({"type": event_type, **extra})

    emit("stage0_start", filename=Path(pdf_path).name)
    # Quick open to get total pages for page_spec parsing
    import pymupdf

    with pymupdf.open(pdf_path) as doc:
        target_pages = parse_page_spec(page_spec, len(doc))

    pdf_sha = pstore.ingest_pdf(pdf_path, pages=target_pages, use_docling=False)
    manifest = pstore.get_manifest(pdf_sha)
    emit("stage0_done", pdf_sha256=pdf_sha, total_pages=manifest.total_pages, cached_pages=manifest.cached_pages)

    # Stage 0/1 Preview Mode (0 LLM calls! Lets human verify page slicing & table detection in UI instantly)
    if stage0_preview_only:
        windows, marks_summary = build_deterministic_section_windows(pdf_sha, pstore, pages=target_pages)
        fw = framework_code or f"PREVIEW_{Path(pdf_path).stem[:24].upper()}"
        ctx = GlobalFrameworkContext(
            framework_code=fw,
            total_marks_target=marks_summary.get("total"),
            unit_marks_targets={k: v for k, v in marks_summary.items() if k != "total"},
            reference_dictionaries=[
                ReferenceKnowledgeBlock(
                    block_code=w.section_code,
                    title=w.title,
                    content=w.initial_text[:4000],
                    pages=list(range(w.start_page, w.end_page + 1)),
                )
                for w in windows
                if w.node_kind == "REFERENCE_ANNEXURE"
            ],
        )
        preview_sections = [
            SectionRequirementContract(
                section_code=w.section_code,
                parent_code=w.parent_code,
                title=w.title,
                marks=w.marks,
                source_pages=list(range(w.start_page, w.end_page + 1)),
                semantic_evidence=SemanticEvidenceSpec(
                    intent_summary=f"[Stage-0 Deterministic Preview — 0 LLM calls] {w.initial_text[:320]}",
                    expected_evidence_artifacts=[f"Captions spotted: {w.table_captions_seen or 'none'}"],
                    mandatory_dimensions=[f"Has worked examples: {w.has_worked_examples}"],
                ),
                verification_status="NEEDS_HUMAN_REVIEW",
            )
            for w in windows
            if w.node_kind in ("FILLABLE_SECTION", "UNIT_HEADER")
        ]
        bundle = link_and_audit_bundle(
            context=ctx,
            sections=preview_sections,
            gates=[],
            traces={},
            source_files=[manifest.filename],
        )
        if triple_store is not None:
            await triple_store.save_bundle(bundle)
        emit("pipeline_done", framework_code=bundle.context.framework_code, sections=len(bundle.sections))
        return bundle, pdf_sha

    active_llm = llm or RunPodVisionToolGateway(settings=cfg)
    emit("scout_start")
    context, windows = await run_document_scout(
        pdf_sha,
        pstore,
        active_llm,
        pages=target_pages,
        framework_hint=framework_code,
    )
    fillable_windows: list[SectionWindow] = [
        w
        for w in windows
        if w.node_kind == "FILLABLE_SECTION"
        or (w.node_kind == "UNIT_HEADER" and w.table_captions_seen)
    ]
    emit("scout_done", framework_code=context.framework_code, fillable_sections=len(fillable_windows))

    checkpoint_dir = data_dir / "checkpoints" / context.framework_code
    sem = asyncio.Semaphore(max(1, cfg.RUNPOD_MAX_CONCURRENT_REQUESTS))

    async def _process_one(win: SectionWindow) -> tuple[SectionRequirementContract, list[EligibilityGateRule], SectionExecutionTrace]:
        async with sem:
            return await run_section_loop_engineered(
                window=win,
                pdf_sha256=pdf_sha,
                pdf_filename=manifest.filename,
                global_context=context,
                store=pstore,
                llm=active_llm,
                checkpoint_dir=checkpoint_dir,
                max_outer_rounds=cfg.MAX_OUTER_ROUNDS,
                max_tool_steps=cfg.MAX_TOOL_STEPS_PER_ROUND,
                run_llm_critic=run_llm_critic,
                on_event=on_event,
            )

    results = await asyncio.gather(*(_process_one(w) for w in fillable_windows))
    sections: list[SectionRequirementContract] = []
    all_gates: list[EligibilityGateRule] = []
    traces: dict[str, SectionExecutionTrace] = {}
    for contract, gates, trace in results:
        sections.append(contract)
        all_gates.extend(gates)
        traces[contract.section_code] = trace

    bundle = link_and_audit_bundle(
        context=context,
        sections=sections,
        gates=all_gates,
        traces=traces,
        source_files=[manifest.filename],
    )
    if triple_store is not None:
        await triple_store.save_bundle(bundle)
    else:
        own_store = SandboxTripleStore(
            base_dir=data_dir,
            database_url=cfg.DATABASE_URL,
            qdrant_url=cfg.QDRANT_URL,
            template_collection=cfg.QDRANT_TEMPLATE_COLLECTION,
            prequal_collection=cfg.QDRANT_PREQUAL_COLLECTION,
        )
        try:
            await own_store.save_bundle(bundle)
        finally:
            own_store.close()

    emit("pipeline_done", framework_code=bundle.context.framework_code, sections=len(bundle.sections))
    return bundle, pdf_sha


async def attach_companion_pdf_to_bundle(
    *,
    framework_code: str,
    companion_pdf_path: str,
    settings: SandboxSettings | None = None,
    perception_store: PerceptionStore | None = None,
    triple_store: SandboxTripleStore | None = None,
    llm: AgentLLMProtocol | None = None,
) -> FrameworkBundleContract:
    cfg = settings or get_settings()
    data_dir = Path(cfg.SANDBOX_DATA_DIR)
    own_store = triple_store is None
    tstore = triple_store or SandboxTripleStore(
        base_dir=data_dir,
        database_url=cfg.DATABASE_URL,
        qdrant_url=cfg.QDRANT_URL,
        template_collection=cfg.QDRANT_TEMPLATE_COLLECTION,
        prequal_collection=cfg.QDRANT_PREQUAL_COLLECTION,
    )
    try:
        existing = await tstore.load_bundle(framework_code)
        comp_bundle, _ = await ingest_template_pdf(
            pdf_path=companion_pdf_path,
            framework_code=f"{framework_code}__COMPANION_TMP",
            settings=cfg,
            perception_store=perception_store,
            triple_store=tstore,
            llm=llm,
        )
        merged = merge_companion_into_bundle(
            existing,
            companion_filename=Path(companion_pdf_path).name,
            companion_sections=comp_bundle.sections,
            companion_gates=comp_bundle.eligibility.rules,
            companion_traces=comp_bundle.traces,
        )
        await tstore.save_bundle(merged)
        return merged
    finally:
        if own_store:
            tstore.close()
