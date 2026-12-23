"""Agent 1: Global Document Scout & multi-page SectionWindow segmenter (zero framework hardcoding)."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

from src.contracts.common import GlobalFrameworkContext, ReferenceKnowledgeBlock, TimeClockSpec
from src.contracts.traces import SectionExecutionTrace
from src.gateway.runpod_client import AgentLLMProtocol
from src.perception.pdf_cache import PerceptionStore

NodeKind = Literal["FILLABLE_SECTION", "PART_HEADER", "UNIT_HEADER", "REFERENCE_ANNEXURE"]

_PART_RE = re.compile(r"^PART\s+([A-Z0-9]+)\s*[:\-–.]?\s*(.*)$", re.IGNORECASE)
_ANNEXURE_RE = re.compile(r"^(?:Annexure|Appendix|Glossary|Schedule)[\s\-–]*([IVX0-9A-Z]*)\s*[:\-–.]?\s*(.*)$", re.IGNORECASE)
_DECLARATION_RE = re.compile(r"^(?:Declaration|Undertaking|Certificate\s+by\s+(?:the\s+)?Head)\s*[:\-–.]?\s*(.*)$", re.IGNORECASE)
_UNIT_RE = re.compile(r"^(?:Criterion|Criteria|Chapter|Pillar|Indicator|Parameter)\s+(\d+)\s*[:\-–.]?\s*(.*)$", re.IGNORECASE)
_DOTTED_SEC_RE = re.compile(r"^(\d+(?:\s*\.\s*\d+){1,4})\.?\s+([A-Za-z].*)$")
_PART_ITEM_RE = re.compile(r"^(\d{1,2})\.\s+([A-Za-z].*)$")
_MARKS_SUFFIX_RE = re.compile(r"^(.*?)\s*\((\d{1,4})\)\s*$")
_MARKS_INLINE_RE = re.compile(r"^(?:Marks|Weightage|Max\.?\s*Marks)\s*[:\-]?\s*(\d{1,4})\b", re.IGNORECASE)
_MARKS_PAREN_ONLY_RE = re.compile(r"^\((\d{1,4})\)$")
_CONTENTS_RE = re.compile(r"\b(?:contents|table of contents)\b", re.IGNORECASE)
_ELIGIBILITY_HINT_RE = re.compile(
    r"\b(?:pre[\s-]?qualifier|eligib|apply\s+for|minimum|shall\s+have|zero\s+for|not\s+exceed)\b",
    re.IGNORECASE,
)


class SectionWindow(BaseModel):
    section_code: str
    parent_code: str | None = None
    title: str
    node_kind: NodeKind = "FILLABLE_SECTION"
    marks: float | None = None
    start_page: int
    end_page: int
    heading_bbox: list[float] | None = None
    initial_text: str = ""
    table_captions_seen: list[str] = Field(default_factory=list)
    has_worked_examples: bool = False
    is_eligibility_candidate: bool = False
    is_container_parent: bool = False


class _ScoutEnrichmentWire(BaseModel):
    framework_code: str = "GENERIC_FRAMEWORK"
    hierarchy_levels: list[str] = Field(default_factory=lambda: ["Part", "Unit", "Section"])
    total_marks_target: float | None = None
    time_clocks: list[TimeClockSpec] = Field(default_factory=list)


def _split_marks(title: str) -> tuple[str, float | None]:
    m = _MARKS_SUFFIX_RE.match(title.strip())
    if not m:
        return title.strip(), None
    return m.group(1).strip(), float(m.group(2))


def _nearest_parent_code(code: str, known_codes: set[str], current_unit: str | None, current_part: str | None) -> str | None:
    probe = code
    while "." in probe:
        probe = probe.rsplit(".", 1)[0]
        if probe in known_codes:
            return probe
    if current_unit and current_unit != code:
        return current_unit
    if current_part and current_part != code:
        return current_part
    return None


def _extract_marks_summary(raw_text: str) -> dict[str, float]:
    """Detect any summary table printing unit numbers + marks + 'Total Marks/Weights NNN'."""
    out: dict[str, float] = {}
    m_total = re.search(r"Total\s+Marks(?:/Weights?)?\s+(\d{2,5})", raw_text, re.IGNORECASE)
    if m_total:
        out["total"] = float(m_total.group(1))
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    for i in range(len(lines) - 2):
        if lines[i].isdigit() and not lines[i + 1].isdigit() and lines[i + 2].isdigit():
            unit_no = int(lines[i])
            val = int(lines[i + 2])
            if 1 <= unit_no <= 25 and 5 <= val <= 1000:
                out[str(unit_no)] = float(val)
    return out


def build_deterministic_section_windows(
    pdf_sha256: str,
    store: PerceptionStore,
    pages: list[int] | None = None,
) -> tuple[list[SectionWindow], dict[str, float]]:
    """Slice cached pages into multi-page SectionWindows without dropping borderless tables or notes."""
    manifest = store.get_manifest(pdf_sha256)
    target_pages = sorted(pages or manifest.cached_pages or list(range(1, manifest.total_pages + 1)))

    windows: list[SectionWindow] = []
    marks_summary: dict[str, float] = {}
    current_part: str | None = None
    current_unit: str | None = None
    active: SectionWindow | None = None
    buf_lines: list[str] = []
    known_codes: set[str] = set()

    def flush_active() -> None:
        nonlocal active, buf_lines
        if active is not None:
            joined = "\n".join(buf_lines).strip()
            active.initial_text = joined
            active.has_worked_examples = bool(re.search(r"\b(?:Example\s+for\s+Table|Example\s+\d|Case\s+1\s*:)", joined, re.I))
            active.is_eligibility_candidate = bool(
                active.section_code.startswith("A.") or _ELIGIBILITY_HINT_RE.search(joined)
            )
            # Promote top-level Criterion/Unit intros that contain real fillable tables (e.g. Table 4A/5A, NAAC Extended Profile).
            if active.node_kind == "UNIT_HEADER" and any(
                not c.lower().startswith("example") for c in active.table_captions_seen
            ):
                active.node_kind = "FILLABLE_SECTION"
            windows.append(active)
        active = None
        buf_lines = []

    for pno in target_pages:
        page = store.get_page(pdf_sha256, pno)
        page_summary = _extract_marks_summary(page.raw_text)
        marks_summary.update(page_summary)

        # Skip pure Table-of-Contents overview pages so TOC rows do not spawn empty duplicate sections.
        first_chunk = "\n".join(ln["text"] for ln in page.text_lines[:8])
        if _CONTENTS_RE.search(first_chunk) and "Page No" in page.raw_text:
            continue

        # Merge split adjacent heading tokens like "1.2." on one line + "Curriculum Structure (30)" right beside/below it.
        merged_lines: list[dict] = []
        i = 0
        raw_lines = page.text_lines
        while i < len(raw_lines):
            cur = raw_lines[i]
            txt = cur["text"].strip()
            if i + 1 < len(raw_lines) and re.match(r"^(?:\d+(?:\.\d+)*\.?|PART\s+[A-Z0-9]+|Criterion\s+\d+)$", txt, re.I):
                nxt = raw_lines[i + 1]
                if abs(float(nxt["bbox"][1]) - float(cur["bbox"][1])) <= 18.0:
                    merged_lines.append({"text": f"{txt} {nxt['text'].strip()}", "bbox": cur["bbox"]})
                    i += 2
                    continue
            merged_lines.append(cur)
            i += 1

        for ln_idx, ln in enumerate(merged_lines):
            txt = ln["text"].strip()
            if not txt or txt.isdigit() or txt.upper() == "NATIONAL BOARD OF ACCREDITATION":
                continue

            m_annex = _ANNEXURE_RE.match(txt)
            m_decl = _DECLARATION_RE.match(txt)
            m_part = _PART_RE.match(txt)
            m_unit = _UNIT_RE.match(txt)
            m_dotted = _DOTTED_SEC_RE.match(txt)
            m_pitem = _PART_ITEM_RE.match(txt) if (current_part and not current_unit) else None

            if m_annex and len(txt) <= 85 and ". " not in txt:
                flush_active()
                suffix = m_annex.group(1).upper() or str(pno)
                code = f"ANNEXURE_{suffix}"
                if code in known_codes:
                    code = f"{code}_P{pno}"
                known_codes.add(code)
                active = SectionWindow(
                    section_code=code,
                    parent_code=None,
                    title=m_annex.group(2).strip() or txt,
                    node_kind="REFERENCE_ANNEXURE",
                    start_page=pno,
                    end_page=pno,
                    heading_bbox=ln["bbox"],
                )
                buf_lines.append(txt)
            elif m_decl and len(txt) <= 80:
                flush_active()
                code = "DECLARATION" if "DECLARATION" not in known_codes else f"DECLARATION_P{pno}"
                known_codes.add(code)
                active = SectionWindow(
                    section_code=code,
                    parent_code=None,
                    title=m_decl.group(1).strip() or txt,
                    node_kind="FILLABLE_SECTION",
                    start_page=pno,
                    end_page=pno,
                    heading_bbox=ln["bbox"],
                )
                buf_lines.append(txt)
            elif m_part:
                flush_active()
                p_code = f"PART_{m_part.group(1).upper()}"
                current_part = p_code
                current_unit = None
                known_codes.add(p_code)
                active = SectionWindow(
                    section_code=p_code,
                    title=m_part.group(2).strip() or p_code,
                    node_kind="PART_HEADER",
                    start_page=pno,
                    end_page=pno,
                    heading_bbox=ln["bbox"],
                )
                buf_lines.append(txt)
            elif m_unit:
                flush_active()
                u_num = m_unit.group(1)
                clean_title, u_marks = _split_marks(m_unit.group(2))
                current_unit = u_num
                known_codes.add(u_num)
                active = SectionWindow(
                    section_code=u_num,
                    parent_code=current_part,
                    title=clean_title or f"Unit {u_num}",
                    node_kind="UNIT_HEADER",
                    marks=u_marks or marks_summary.get(u_num),
                    start_page=pno,
                    end_page=pno,
                    heading_bbox=ln["bbox"],
                )
                buf_lines.append(txt)
            elif m_dotted:
                raw_code = re.sub(r"\s+", "", m_dotted.group(1))
                major_num = int(raw_code.split(".")[0])
                clean_title, s_marks = _split_marks(m_dotted.group(2))
                # Ignore decimal calculation outputs (e.g. "96.67 Average ER = ..."), prose lines, or duplicates.
                if (
                    major_num < 1
                    or major_num > 25
                    or "=" in clean_title
                    or len(clean_title) < 3
                    or clean_title[0].islower()
                    or raw_code in known_codes
                ):
                    if active is not None:
                        active.end_page = max(active.end_page, pno)
                        buf_lines.append(txt)
                    continue
                # Multiline marks lookahead when "(10)" / "Weightage: 20" wraps onto the next 1-2 lines.
                if s_marks is None:
                    for probe_ln in merged_lines[ln_idx + 1 : ln_idx + 3]:
                        ptxt = probe_ln["text"].strip()
                        if _DOTTED_SEC_RE.match(ptxt) or _UNIT_RE.match(ptxt) or _PART_RE.match(ptxt):
                            break
                        _, pm = _split_marks(ptxt)
                        m_in = _MARKS_INLINE_RE.match(ptxt) or _MARKS_PAREN_ONLY_RE.match(ptxt)
                        if pm is not None:
                            s_marks = pm
                            break
                        if m_in:
                            s_marks = float(m_in.group(1))
                            break
                flush_active()
                parent = _nearest_parent_code(raw_code, known_codes, current_unit, current_part)
                known_codes.add(raw_code)
                active = SectionWindow(
                    section_code=raw_code,
                    parent_code=parent,
                    title=clean_title,
                    node_kind="FILLABLE_SECTION",
                    marks=s_marks,
                    start_page=pno,
                    end_page=pno,
                    heading_bbox=ln["bbox"],
                )
                buf_lines.append(txt)
            elif m_pitem and active and (active.node_kind == "PART_HEADER" or active.section_code.startswith("A.")):
                item_no = m_pitem.group(1)
                clean_title = m_pitem.group(2).strip().rstrip(":")
                p_letter = (current_part or "PART_A").replace("PART_", "")
                code = f"{p_letter}.{item_no}"
                # Avoid splitting numbered sub-notes ("1. Shall have...") or repeating an already-seen Part A item.
                if code in known_codes or clean_title.lower().startswith(("shall ", "we need ", "faculty members ")):
                    active.end_page = max(active.end_page, pno)
                    buf_lines.append(txt)
                    continue
                flush_active()
                known_codes.add(code)
                active = SectionWindow(
                    section_code=code,
                    parent_code=current_part,
                    title=clean_title,
                    node_kind="FILLABLE_SECTION",
                    start_page=pno,
                    end_page=pno,
                    heading_bbox=ln["bbox"],
                )
                buf_lines.append(txt)
            else:
                # Only synthesize a PAGE_N fallback when user explicitly sliced mid-document pages; skip cover front-matter on full PDFs.
                if active is None:
                    if pages is None:
                        continue
                    code = f"PAGE_{pno}"
                    active = SectionWindow(
                        section_code=code,
                        title=f"Page {pno} Content",
                        node_kind="FILLABLE_SECTION",
                        start_page=pno,
                        end_page=pno,
                    )
                active.end_page = max(active.end_page, pno)
                buf_lines.append(txt)
                # Attach printed table captions inline in reading order so multi-section pages never steal a neighbor's table.
                if txt in page.table_captions and txt not in active.table_captions_seen:
                    active.table_captions_seen.append(txt)

    flush_active()
    parent_codes_with_children = {
        w.parent_code for w in windows if w.node_kind == "FILLABLE_SECTION" and w.parent_code
    }
    for w in windows:
        non_ex_caps = [c for c in w.table_captions_seen if not c.lower().startswith("example")]
        if (
            w.node_kind == "FILLABLE_SECTION"
            and w.section_code in parent_codes_with_children
            and not non_ex_caps
            and len(w.initial_text) < 400
        ):
            w.is_container_parent = True
    return windows, marks_summary


async def run_document_scout(
    pdf_sha256: str,
    store: PerceptionStore,
    llm: AgentLLMProtocol | None = None,
    *,
    pages: list[int] | None = None,
    framework_hint: str | None = None,
    trace: SectionExecutionTrace | None = None,
) -> tuple[GlobalFrameworkContext, list[SectionWindow]]:
    """Build SectionWindows deterministically + make 1 optional LLM Scout call for clocks & metadata."""
    windows, marks_summary = build_deterministic_section_windows(pdf_sha256, store, pages=pages)
    manifest = store.get_manifest(pdf_sha256)

    ref_blocks = [
        ReferenceKnowledgeBlock(
            block_code=w.section_code,
            title=w.title,
            content=w.initial_text[:20000],
            pages=list(range(w.start_page, w.end_page + 1)),
        )
        for w in windows
        if w.node_kind == "REFERENCE_ANNEXURE"
    ]
    unit_targets = {k: v for k, v in marks_summary.items() if k != "total"}
    ctx = GlobalFrameworkContext(
        framework_code=(framework_hint or Path_slug(manifest.filename)),
        hierarchy_levels=["Part", "Unit", "Section"],
        total_marks_target=marks_summary.get("total"),
        unit_marks_targets=unit_targets,
        reference_dictionaries=ref_blocks,
    )

    if llm is not None:
        sample_pages = sorted((pages or manifest.cached_pages)[:6])
        front_excerpt = "\n\n".join(
            f"--- PAGE {p} ---\n{store.get_page(pdf_sha256, p).raw_text[:2500]}" for p in sample_pages
        )
        clock_notes = "\n".join(
            ln
            for w in windows
            for ln in w.initial_text.splitlines()
            if re.search(r"\b(?:CAY|LYG|CFY|Academic Year|Financial Year|Assessment Period)\s*=", ln, re.I)
        )[:3000]
        enriched, usage = await llm.generate_structured(
            system_prompt=(
                "You are a Document Scout for accreditation templates. "
                "Identify the framework slug, hierarchy levels, total marks (if printed), "
                "and relative time-clock definitions (like CAY, LYG, CFY or Y1..Y5) printed in the excerpt."
            ),
            user_prompt=f"Front pages:\n{front_excerpt}\n\nDetected clock legends:\n{clock_notes}",
            response_model=_ScoutEnrichmentWire,
            max_tokens=2048,
        )
        if trace is not None:
            trace.record_usage(usage, round_index=1)
        if not framework_hint and enriched.framework_code:
            ctx.framework_code = enriched.framework_code
        if enriched.hierarchy_levels:
            ctx.hierarchy_levels = enriched.hierarchy_levels
        if ctx.total_marks_target is None and enriched.total_marks_target is not None:
            ctx.total_marks_target = enriched.total_marks_target
        if enriched.time_clocks:
            ctx.time_clocks = enriched.time_clocks

    return ctx, windows


def Path_slug(filename: str) -> str:
    stem = re.sub(r"\.[^.]+$", "", filename)
    slug = re.sub(r"[^A-Za-z0-9]+", "_", stem).strip("_").upper()
    return slug[:40] or "CUSTOM_TEMPLATE"
