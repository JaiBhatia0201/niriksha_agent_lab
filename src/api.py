"""FastAPI backend powering the Sandbox Document Gateway Studio UI (http://localhost:8090)."""
from __future__ import annotations

import asyncio
import json
import re
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel

from src.adapters.niriksha_v2_adapter import to_niriksha_pre_qualifier_pack, to_niriksha_template_fields
from src.agents.global_linker import link_and_audit_bundle, merge_companion_into_bundle
from src.agents.loop_graph import run_section_loop_engineered
from src.agents.scout import SectionWindow, run_document_scout
from src.config import SandboxSettings, get_settings
from src.contracts.common import VerificationIssue
from src.contracts.eligibility import EligibilityGateRule, FrameworkBundleContract
from src.contracts.section import SectionRequirementContract, SemanticEvidenceSpec
from src.contracts.traces import SectionExecutionTrace
from src.evals.golden_schema import GoldenEvalCase
from src.evals.runner import evaluate_bundle_against_golden, render_human_eval_scorecard_html
from src.gateway.runpod_client import RunPodVisionToolGateway
from src.perception.pdf_cache import PerceptionStore, TemplatePerceptionError
from src.storage.triple_store import SandboxTripleStore, default_fastembed_fn, deterministic_hash_embedding
from src.tools.math_sandbox import MathEvalError, compile_and_eval_formula

REPO_ROOT = Path(__file__).resolve().parent.parent
UI_PATH = Path(__file__).resolve().parent / "ui" / "gateway_studio.html"
SAMPLE_NBA_PDF = REPO_ROOT / "real_samples" / "templates" / "2-SAR-UG-EG-T1_1 August 2024_revised_Format_20240801144723 (2) (1).pdf"
GOLDEN_PATH = REPO_ROOT / "tests" / "fixtures" / "golden_dataset_nba.json"


def parse_page_range(raw: str | None) -> list[int] | None:
    if not raw or not raw.strip():
        return None
    pages: set[int] = set()
    for part in raw.split(","):
        p = part.strip()
        if not p:
            continue
        if "-" in p:
            a, b = p.split("-", 1)
            if a.strip().isdigit() and b.strip().isdigit():
                lo, hi = int(a.strip()), int(b.strip())
                pages.update(range(min(lo, hi), max(lo, hi) + 1))
        elif p.isdigit():
            pages.add(int(p))
    return sorted(pages) or None


class FormulaTestRequest(BaseModel):
    expression: str
    inputs: dict[str, float | int | bool] = {}


class OverrideSectionRequest(BaseModel):
    section_code: str
    title: str | None = None
    intent_summary: str | None = None
    expected_evidence_artifacts: list[str] | None = None
    mandatory_dimensions: list[str] | None = None


class PromoteGoldenRequest(BaseModel):
    section_code: str
    category: str = "edge"
    expected_behavior: str
    expected_leaf_columns: int | None = None


def _build_stage0_preview_contract(win: SectionWindow, pdf_sha: str, store: PerceptionStore) -> SectionRequirementContract:
    """Create a transparent zero-LLM preview contract so users can inspect Stage 0 + Scout before running RunPod."""
    tables_preview = []
    for pno in range(win.start_page, win.end_page + 1):
        page = store.get_page(pdf_sha, pno)
        for idx, t in enumerate(page.tables):
            if t.is_example:
                continue
            if t.caption and win.table_captions_seen and t.caption not in win.table_captions_seen:
                continue
            from src.contracts.section import TableOrFormBlueprint

            hdr = t.grid_cells[:1] if t.grid_cells else []
            if hdr:
                tables_preview.append(
                    TableOrFormBlueprint.from_header_grid(
                        table_id=t.caption or f"p{pno}_t{idx+1}",
                        caption=t.caption or f"Detected by {t.detector} on p.{pno}",
                        header_rows=hdr,
                        page_span=[pno],
                        bbox=t.bbox,
                    )
                )
            elif t.detector == "caption_region":
                tables_preview.append(
                    TableOrFormBlueprint(
                        table_id=f"cap_p{pno}_{idx+1}",
                        caption=t.caption or "",
                        archetype="repeating_entity_table",
                        page_span=[pno],
                        bbox=t.bbox,
                    )
                )
    return SectionRequirementContract(
        section_code=win.section_code,
        parent_code=win.parent_code,
        title=win.title,
        marks=win.marks,
        source_pages=list(range(win.start_page, win.end_page + 1)),
        semantic_evidence=SemanticEvidenceSpec(
            intent_summary=f"[Stage 0 Preview — 0 LLM calls] Raw text length: {len(win.initial_text)} chars.",
            expected_evidence_artifacts=["Run Full Agentic Loop (with LLM_API_KEY) to extract semantic artifacts"],
            mandatory_dimensions=[f"Captions seen: {len(win.table_captions_seen)}", f"Worked examples: {win.has_worked_examples}"],
        ),
        tables=tables_preview,
        verification_status="NEEDS_HUMAN_REVIEW",
        unresolved_issues=[
            VerificationIssue(code="PREVIEW_ONLY", message="Stage 0 deterministic preview only; agent loop not yet run.", severity="warning")
        ],
    )


def create_app(data_dir: Path | None = None, settings: SandboxSettings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    base_dir = Path(data_dir) if data_dir is not None else cfg.SANDBOX_DATA_DIR
    store = PerceptionStore(cache_dir=base_dir / "cache")
    triple_store = SandboxTripleStore(
        base_dir=base_dir,
        embed_fn=deterministic_hash_embedding if data_dir is not None else default_fastembed_fn,
        database_url=None if data_dir is not None else cfg.DATABASE_URL,
        qdrant_url=None if data_dir is not None else cfg.QDRANT_URL,
        template_collection=cfg.QDRANT_TEMPLATE_COLLECTION,
        prequal_collection=cfg.QDRANT_PREQUAL_COLLECTION,
    )
    pdf_sha_by_fw: dict[str, str] = {}
    sha_index_path = base_dir / "fw_sha_index.json"
    if sha_index_path.exists():
        try:
            pdf_sha_by_fw.update(json.loads(sha_index_path.read_text("utf-8")))
        except Exception:
            pass

    def _save_sha_index() -> None:
        base_dir.mkdir(parents=True, exist_ok=True)
        sha_index_path.write_text(json.dumps(pdf_sha_by_fw, indent=2), encoding="utf-8")

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        triple_store.close()

    app = FastAPI(title="Niriksha Agent Lab — Document Gateway Studio", version="0.2.0", lifespan=lifespan)

    @app.get("/", response_class=HTMLResponse)
    async def studio_home() -> HTMLResponse:
        return HTMLResponse(UI_PATH.read_text(encoding="utf-8"))

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "model": cfg.LLM_MODEL,
            "context_window": cfg.RUNPOD_CONTEXT_WINDOW,
            "timeout_seconds": cfg.RUNPOD_TIMEOUT_SECONDS,
            "max_concurrency": cfg.RUNPOD_MAX_CONCURRENT_REQUESTS,
            "llm_configured": cfg.is_llm_configured,
            "sample_nba_available": SAMPLE_NBA_PDF.is_file(),
        }

    @app.get("/api/bundles")
    async def list_bundles() -> dict[str, Any]:
        return {"bundles": triple_store.list_bundles()}

    @app.post("/api/admin/clear-db")
    async def clear_db_endpoint() -> dict[str, Any]:
        deleted = await triple_store.clear_db()
        return {"status": "cleared", **deleted}

    @app.post("/api/bundles/ingest")
    async def ingest_pdf_endpoint(
        file: UploadFile | None = File(None),
        use_sample_nba: bool = Form(False),
        page_range: str = Form(""),  # Blank = process full document semantically
        mode: str = Form("preview"),  # "preview" (0 LLM calls) | "agentic" (full Dual-Loop)
    ) -> dict[str, Any]:
        tmp_path: Path | None = None
        if use_sample_nba:
            if not SAMPLE_NBA_PDF.is_file():
                raise HTTPException(404, "Sample NBA PDF not found in real_samples/templates/.")
            pdf_path = SAMPLE_NBA_PDF
            display_name = SAMPLE_NBA_PDF.name
        elif file and file.filename:
            data = await file.read()
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
                tf.write(data)
                tmp_path = Path(tf.name)
            pdf_path = tmp_path
            display_name = file.filename
        else:
            raise HTTPException(400, "Upload a PDF file or check 'Use Sample NBA PDF'.")

        pages = parse_page_range(page_range)
        use_agentic = mode == "agentic"
        if use_agentic and not cfg.is_llm_configured:
            raise HTTPException(400, "LLM_BASE_URL / LLM_API_KEY not configured in .env yet. Use Preview mode or configure .env.")

        def _tlog(msg: str) -> None:
            print(f"[INGEST] {msg}", flush=True)

        try:
            _tlog(f"START file='{display_name}' mode={mode} pages={pages or 'ALL'}")
            sha = store.ingest_pdf(str(pdf_path), pages=pages, use_docling=False)
            _tlog(f"Stage 0 perception cached (sha={sha[:10]}). Running Document Scout...")
            llm = RunPodVisionToolGateway(settings=cfg) if use_agentic else None
            context, windows = await run_document_scout(sha, store, llm, pages=pages)
            fillable = [w for w in windows if w.node_kind == "FILLABLE_SECTION"]
            _tlog(f"Scout complete -> framework='{context.framework_code}', {len(fillable)} fillable sections found.")

            sections: list[SectionRequirementContract] = []
            gates: list[EligibilityGateRule] = []
            traces: dict[str, SectionExecutionTrace] = {}

            if not use_agentic:
                for win in fillable:
                    sections.append(_build_stage0_preview_contract(win, sha, store))
                    traces[win.section_code] = SectionExecutionTrace(section_code=win.section_code, final_status="PREVIEW")
                _tlog(f"Preview built for {len(sections)} sections (0 LLM calls).")
            else:
                assert llm is not None
                sem = asyncio.Semaphore(max(1, cfg.RUNPOD_MAX_CONCURRENT_REQUESTS))
                done_count = 0
                total_count = len(fillable)

                def _on_loop_event(ev: dict[str, Any]) -> None:
                    kind = ev.get("event", "")
                    sec_code = ev.get("section_code", "?")
                    if kind == "cache_hit":
                        _tlog(f"  [{sec_code}] checkpoint hit (reusing verified contract)")
                    elif kind == "act_start":
                        _tlog(f"  [{sec_code}] Round {ev.get('round')} ACT -> calling RunPod LLM...")
                    elif kind == "observe_done":
                        passed = ev.get("passed")
                        errs = ev.get("errors") or []
                        status_txt = "PASS" if passed else f"RETRY ({len(errs)} issues)"
                        _tlog(f"  [{sec_code}] Round {ev.get('round')} OBSERVE -> {status_txt}")

                async def _run_one(win: SectionWindow):
                    nonlocal done_count
                    async with sem:
                        res = await run_section_loop_engineered(
                            window=win,
                            pdf_sha256=sha,
                            pdf_filename=display_name,
                            global_context=context,
                            store=store,
                            llm=llm,
                            checkpoint_dir=base_dir / "checkpoints",
                            max_outer_rounds=cfg.MAX_OUTER_ROUNDS,
                            max_tool_steps=cfg.MAX_TOOL_STEPS_PER_ROUND,
                            on_event=_on_loop_event,
                        )
                        done_count += 1
                        _tlog(f"Progress: {done_count}/{total_count} done ({win.section_code} -> {res[0].verification_status})")
                        return res

                results = await asyncio.gather(*(_run_one(w) for w in fillable), return_exceptions=True)
                for win, item in zip(fillable, results):
                    if isinstance(item, Exception):
                        _tlog(f"  [{win.section_code}] ERROR: {item}")
                        sections.append(
                            SectionRequirementContract(
                                section_code=win.section_code,
                                parent_code=win.parent_code,
                                title=win.title,
                                marks=win.marks,
                                source_pages=list(range(win.start_page, win.end_page + 1)),
                                verification_status="NEEDS_HUMAN_REVIEW",
                                unresolved_issues=[
                                    VerificationIssue(code="SECTION_RUNTIME_ERROR", message=str(item), severity="error")
                                ],
                            )
                        )
                        traces[win.section_code] = SectionExecutionTrace(
                            section_code=win.section_code,
                            final_status="NEEDS_HUMAN_REVIEW",
                        )
                        continue
                    sec, g_list, tr = item
                    sections.append(sec)
                    gates.extend(g_list)
                    traces[sec.section_code] = tr

            _tlog("Linking cross-section variable graph & saving to Vault + Postgres + Qdrant (BAAI)...")
            bundle = link_and_audit_bundle(
                context=context,
                source_files=[display_name],
                sections=sections,
                gates=gates,
                traces=traces,
            )
            receipt = await triple_store.save_bundle(bundle)
            pdf_sha_by_fw[bundle.context.framework_code] = sha
            _save_sha_index()
            _tlog(f"DONE '{bundle.context.framework_code}' -> {receipt}")
            return {"receipt": receipt, "bundle": bundle.model_dump(), "pdf_sha256": sha, "mode": mode}
        except TemplatePerceptionError as exc:
            raise HTTPException(400, str(exc)) from exc
        finally:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)

    @app.post("/api/bundles/{framework_code}/attach")
    async def attach_companion_pdf(
        framework_code: str,
        file: UploadFile = File(...),
    ) -> dict[str, Any]:
        if not cfg.is_llm_configured:
            raise HTTPException(400, "LLM_BASE_URL / LLM_API_KEY required to extract companion Pre-Qualifier PDF.")
        existing = await triple_store.load_bundle(framework_code)
        data = await file.read()
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
            tf.write(data)
            tmp_path = Path(tf.name)
        try:
            sha = store.ingest_pdf(str(tmp_path), use_docling=False)
            llm = RunPodVisionToolGateway(settings=cfg)
            _ctx, windows = await run_document_scout(sha, store, llm)
            comp_secs, comp_gates, comp_traces = [], [], {}
            for win in windows:
                if win.node_kind != "FILLABLE_SECTION":
                    continue
                sec, gl, tr = await run_section_loop_engineered(
                    window=win,
                    pdf_sha256=sha,
                    pdf_filename=file.filename or "companion.pdf",
                    global_context=existing.context,
                    store=store,
                    llm=llm,
                    checkpoint_dir=base_dir / "checkpoints",
                )
                comp_secs.append(sec)
                comp_gates.extend(gl)
                comp_traces[sec.section_code] = tr
            merged = merge_companion_into_bundle(
                existing,
                companion_filename=file.filename or "companion.pdf",
                companion_sections=comp_secs,
                companion_gates=comp_gates,
                companion_traces=comp_traces,
            )
            receipt = await triple_store.save_bundle(merged)
            return {"receipt": receipt, "bundle": merged.model_dump()}
        finally:
            tmp_path.unlink(missing_ok=True)

    @app.get("/api/bundles/{framework_code}")
    async def get_bundle(framework_code: str) -> dict[str, Any]:
        try:
            bundle = await triple_store.load_bundle(framework_code)
        except FileNotFoundError as exc:
            raise HTTPException(404, str(exc)) from exc
        sha = pdf_sha_by_fw.get(framework_code)
        total_pages = store.get_manifest(sha).total_pages if sha else 1
        return {"bundle": bundle.model_dump(), "pdf_sha256": sha, "total_pages": total_pages}

    @app.get("/api/bundles/{framework_code}/pages/{page_no}/image")
    async def get_page_image(framework_code: str, page_no: int) -> Response:
        sha = pdf_sha_by_fw.get(framework_code)
        if not sha:
            raise HTTPException(404, "No cached PDF found for this bundle.")
        try:
            png = store.render_crop_png(sha, page_no, dpi=150, max_edge=1300)
        except TemplatePerceptionError as exc:
            raise HTTPException(400, str(exc)) from exc
        return Response(content=png, media_type="image/png")

    @app.get("/api/bundles/{framework_code}/pages/{page_no}/boxes")
    async def get_page_boxes(framework_code: str, page_no: int) -> dict[str, Any]:
        sha = pdf_sha_by_fw.get(framework_code)
        if not sha:
            raise HTTPException(404, "No cached PDF found for this bundle.")
        page = store.get_page(sha, page_no)
        return {
            "page_number": page.page_number,
            "width": page.width,
            "height": page.height,
            "tables": [t.model_dump() for t in page.tables],
            "captions": page.table_captions,
        }

    @app.get("/api/bundles/{framework_code}/niriksha-export")
    async def export_niriksha(framework_code: str) -> dict[str, Any]:
        bundle = await triple_store.load_bundle(framework_code)
        return {
            "template_fields": to_niriksha_template_fields(bundle),
            "pre_qualifier_pack": to_niriksha_pre_qualifier_pack(bundle),
        }

    @app.post("/api/formula/test")
    async def test_formula(req: FormulaTestRequest) -> dict[str, Any]:
        try:
            val = compile_and_eval_formula(req.expression, req.inputs)
            return {"ok": True, "result": val}
        except MathEvalError as exc:
            return {"ok": False, "error": str(exc)}

    @app.post("/api/bundles/{framework_code}/override")
    async def override_section(framework_code: str, req: OverrideSectionRequest) -> dict[str, Any]:
        bundle = await triple_store.load_bundle(framework_code)
        target = next((s for s in bundle.sections if s.section_code == req.section_code), None)
        if target is None:
            raise HTTPException(404, f"Section '{req.section_code}' not found.")
        if req.title is not None:
            target.title = req.title
        if req.intent_summary is not None:
            target.semantic_evidence.intent_summary = req.intent_summary
        if req.expected_evidence_artifacts is not None:
            target.semantic_evidence.expected_evidence_artifacts = req.expected_evidence_artifacts
        if req.mandatory_dimensions is not None:
            target.semantic_evidence.mandatory_dimensions = req.mandatory_dimensions
        target.verification_status = "VERIFIED"
        await triple_store.save_bundle(bundle)
        return {"ok": True, "section": target.model_dump()}

    @app.post("/api/bundles/{framework_code}/promote-golden")
    async def promote_golden(framework_code: str, req: PromoteGoldenRequest) -> dict[str, Any]:
        golden_file = GOLDEN_PATH
        golden_file.parent.mkdir(parents=True, exist_ok=True)
        existing = json.loads(golden_file.read_text("utf-8")) if golden_file.exists() else []
        slug = re.sub(r"[^A-Za-z0-9._-]+", "-", f"{req.category.upper()}-{req.section_code}")
        case = GoldenEvalCase(
            case_id=slug,
            category=req.category,  # type: ignore[arg-type]
            section_code=req.section_code,
            title=req.section_code,
            expected_behavior=req.expected_behavior,
            expected_leaf_columns=req.expected_leaf_columns,
        )
        existing = [c for c in existing if c.get("case_id") != slug] + [case.model_dump()]
        golden_file.write_text(json.dumps(existing, indent=2), encoding="utf-8")
        return {"ok": True, "case": case.model_dump(), "total_golden_cases": len(existing)}

    @app.post("/api/bundles/{framework_code}/eval")
    async def run_eval(framework_code: str, use_llm_judge: bool = False) -> dict[str, Any]:
        bundle = await triple_store.load_bundle(framework_code)
        if not GOLDEN_PATH.exists():
            raise HTTPException(404, "Golden dataset not found.")
        judge = RunPodVisionToolGateway(settings=cfg) if (use_llm_judge and cfg.is_llm_configured) else None
        report = await evaluate_bundle_against_golden(bundle, GOLDEN_PATH, judge_llm=judge)
        out_html = render_human_eval_scorecard_html(report, bundle, base_dir / "reports" / f"{framework_code}_scorecard.html")
        return {
            "report": report.model_dump(),
            "scorecard_path": str(out_html),
            "scorecard_url": f"/api/bundles/{framework_code}/scorecard",
        }

    @app.get("/api/bundles/{framework_code}/scorecard", response_class=HTMLResponse)
    async def view_scorecard(framework_code: str) -> HTMLResponse:
        path = base_dir / "reports" / f"{framework_code}_scorecard.html"
        if not path.is_file():
            raise HTTPException(404, "Run Eval Scorecard first to generate the HTML report.")
        return HTMLResponse(path.read_text(encoding="utf-8"))

    return app
