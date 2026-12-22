"""Optional live RunPod muse-glimmer-1.5-30b end-to-end check (skipped when LLM_API_KEY is unset)."""
from __future__ import annotations

import os
from pathlib import Path
import pytest

from src.config import get_settings
from src.agents.global_linker import link_and_audit_bundle
from src.agents.loop_graph import run_section_loop_engineered
from src.agents.scout import run_document_scout
from src.evals.runner import evaluate_bundle_against_golden, render_human_eval_scorecard_html
from src.gateway.runpod_client import RunPodVisionToolGateway
from src.perception.pdf_cache import PerceptionStore

NBA_PDF = Path("real_samples/templates/2-SAR-UG-EG-T1_1 August 2024_revised_Format_20240801144723 (2) (1).pdf")
GOLDEN = Path("tests/fixtures/golden_dataset_nba.json")


@pytest.mark.skipif(not get_settings().is_llm_configured, reason="Configure LLM_BASE_URL and LLM_API_KEY in .env to run live RunPod test.")
@pytest.mark.asyncio
async def test_live_runpod_muse_glimmer_slice_pages_6_14_35(tmp_path: Path):
    cfg = get_settings()
    store = PerceptionStore(cache_dir=tmp_path / "cache")
    sha = store.ingest_pdf(str(NBA_PDF), pages=[6, 14, 35], use_docling=False)
    llm = RunPodVisionToolGateway(settings=cfg)
    ctx, windows = await run_document_scout(sha, store, llm, pages=[6, 14, 35])
    sections, gates, traces = [], [], {}
    for w in windows:
        if w.node_kind != "FILLABLE_SECTION":
            continue
        sec, gl, tr = await run_section_loop_engineered(
            window=w,
            pdf_sha256=sha,
            pdf_filename=NBA_PDF.name,
            global_context=ctx,
            store=store,
            llm=llm,
            checkpoint_dir=tmp_path / "cp",
            max_outer_rounds=cfg.MAX_OUTER_ROUNDS,
            max_tool_steps=cfg.MAX_TOOL_STEPS_PER_ROUND,
        )
        sections.append(sec)
        gates.extend(gl)
        traces[sec.section_code] = tr
    bundle = link_and_audit_bundle(context=ctx, source_files=[NBA_PDF.name], sections=sections, gates=gates, traces=traces)
    assert len(bundle.sections) >= 1
    out = tmp_path / "live_scorecard.html"
    rep = await evaluate_bundle_against_golden(bundle, GOLDEN)
    render_human_eval_scorecard_html(rep, bundle, out)
    assert out.exists()
