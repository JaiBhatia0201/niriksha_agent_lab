"""7-Tool Workbench exposed to the autonomous ReAct Section Agent, with Lecture 18 ToolTracker logging."""
from __future__ import annotations

import json
import time
from typing import Any

from pydantic import BaseModel

from src.contracts.common import GlobalFrameworkContext
from src.contracts.section import CompiledFormulaSpec, WorkedExampleTest
from src.contracts.traces import SectionExecutionTrace, ToolCallRecord
from src.perception.pdf_cache import PerceptionStore, TemplatePerceptionError
from src.tools.math_sandbox import MathEvalError, compile_and_eval_formula, run_worked_example
from src.tools.quote_verifier import verify_quote_on_pages


class ToolExecutionResult(BaseModel):
    text_observation: str
    image_png: bytes | None = None
    submitted_payload: dict[str, Any] | None = None
    duplicate_skipped: bool = False


def tools_openai_schema() -> list[dict[str, Any]]:
    """OpenAI-compatible function schemas for the 7 autonomous agent tools."""
    return [
        {
            "type": "function",
            "function": {
                "name": "read_page_layout",
                "description": "Read digital text, line coordinates, and table captions for a page (useful to peek page+1 for multi-page split tables or footnotes).",
                "parameters": {
                    "type": "object",
                    "properties": {"page_number": {"type": "integer"}},
                    "required": ["page_number"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "detect_tables_docling",
                "description": "Detect ruled AND borderless/unruled tables on a page using Docling + PyMuPDF + caption regions.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "page_number": {"type": "integer"},
                        "use_neural_docling": {"type": "boolean", "default": False},
                    },
                    "required": ["page_number"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "view_pdf_region_image",
                "description": "Render a high-resolution PNG crop of a PDF page (or bbox [x0,y0,x1,y1]) to visually inspect merged headers, borderless tables, or 2D stacked fractions like AF1/RF1.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "page_number": {"type": "integer"},
                        "bbox": {"type": "array", "items": {"type": "number"}},
                    },
                    "required": ["page_number"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "test_formula_python",
                "description": "Test a Python/simpleeval math expression deterministically against sample inputs (and optional expected output from a worked example).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "expression": {"type": "string"},
                        "inputs": {"type": "object"},
                        "expected_output": {"type": "number"},
                    },
                    "required": ["expression", "inputs"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "verify_verbatim_quote",
                "description": "Verify that a quoted eligibility rule or threshold appears verbatim on a PDF page.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "page_number": {"type": "integer"},
                        "quote": {"type": "string"},
                    },
                    "required": ["page_number", "quote"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "lookup_global_context",
                "description": "Inspect global framework metadata: time_clocks (CAY/LYG/CFY), marks_targets, or reference_dictionaries (WK/PO/Clusters).",
                "parameters": {
                    "type": "object",
                    "properties": {"kind": {"type": "string", "enum": ["time_clocks", "marks_targets", "reference_dictionaries"]}},
                    "required": ["kind"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "submit_section_contract",
                "description": "Submit the completed SectionRequirementContract JSON (+ optional eligibility_rules list) for independent verification.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "section_contract": {"type": "object"},
                        "eligibility_rules": {"type": "array", "items": {"type": "object"}},
                    },
                    "required": ["section_contract"],
                },
            },
        },
    ]


class AgentToolWorkbench:
    """Executes tool calls deterministically, prevents duplicate spin loops, and records Lecture 18 traces."""

    def __init__(
        self,
        *,
        pdf_sha256: str,
        pdf_filename: str,
        store: PerceptionStore,
        global_context: GlobalFrameworkContext,
    ) -> None:
        self.pdf_sha256 = pdf_sha256
        self.pdf_filename = pdf_filename
        self.store = store
        self.global_context = global_context
        self._dedup_cache: dict[str, ToolExecutionResult] = {}

    def reset_dedup_cache(self) -> None:
        self._dedup_cache.clear()

    def execute(
        self,
        tool_name: str,
        tool_args: dict[str, Any],
        trace: SectionExecutionTrace,
        *,
        round_index: int = 1,
    ) -> ToolExecutionResult:
        canonical_key = f"{tool_name}:{json.dumps(tool_args, sort_keys=True, default=str)}"
        rnd = trace.ensure_round(round_index)
        step_no = len(rnd.tool_calls) + 1

        # Guard against an agent calling the exact same tool+args repeatedly inside one round.
        if tool_name != "submit_section_contract" and canonical_key in self._dedup_cache:
            cached = self._dedup_cache[canonical_key]
            trace.record_tool(
                ToolCallRecord(
                    step=step_no,
                    tool_name=tool_name,
                    arguments=tool_args,
                    result_summary=f"[DUPLICATE CACHED] {cached.text_observation[:180]}",
                    duration_ms=0.0,
                    had_image=cached.image_png is not None,
                    cached_duplicate=True,
                ),
                round_index=round_index,
            )
            return ToolExecutionResult(
                text_observation=(
                    "You already called this exact tool with the exact same arguments. "
                    "Use the previous result and move forward:\n" + cached.text_observation[:1200]
                ),
                duplicate_skipped=True,
            )

        t0 = time.perf_counter()
        result = self._dispatch(tool_name, tool_args)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        if tool_name != "submit_section_contract":
            self._dedup_cache[canonical_key] = result

        trace.record_tool(
            ToolCallRecord(
                step=step_no,
                tool_name=tool_name,
                arguments=tool_args,
                result_summary=result.text_observation[:240],
                duration_ms=elapsed_ms,
                had_image=result.image_png is not None,
            ),
            round_index=round_index,
        )
        return result

    def _dispatch(self, tool_name: str, args: dict[str, Any]) -> ToolExecutionResult:
        try:
            if tool_name == "read_page_layout":
                pno = int(args["page_number"])
                page = self.store.get_page(self.pdf_sha256, pno)
                caps = "; ".join(page.table_captions) or "none"
                obs = (
                    f"Page {pno} ({page.width:.0f}x{page.height:.0f}pt) | "
                    f"Captions: {caps} | Math signal: {page.has_math_signal}\n"
                    f"{page.raw_text[:8000]}"
                )
                return ToolExecutionResult(text_observation=obs)

            if tool_name == "detect_tables_docling":
                pno = int(args["page_number"])
                if bool(args.get("use_neural_docling", False)):
                    self.store.run_docling_for_page(self.pdf_sha256, pno)
                page = self.store.get_page(self.pdf_sha256, pno)
                summary = [
                    {
                        "detector": t.detector,
                        "bbox": t.bbox,
                        "caption": t.caption,
                        "is_example": t.is_example,
                        "rows_preview": t.grid_cells[:12],
                    }
                    for t in page.tables
                ]
                return ToolExecutionResult(
                    text_observation=(
                        f"Detected {len(summary)} table candidate(s) on page {pno}:\n"
                        + json.dumps(summary, ensure_ascii=False)[:10000]
                    )
                )

            if tool_name == "view_pdf_region_image":
                pno = int(args["page_number"])
                bbox = args.get("bbox")
                png = self.store.render_crop_png(self.pdf_sha256, pno, bbox=bbox)
                return ToolExecutionResult(
                    text_observation=f"Rendered PNG crop of page {pno} (bbox={bbox or 'full_page'}, {len(png)} bytes). Inspect visually.",
                    image_png=png,
                )

            if tool_name == "test_formula_python":
                expr = str(args["expression"])
                inputs = dict(args.get("inputs") or {})
                expected = args.get("expected_output")
                if expected is not None:
                    res = run_worked_example(
                        CompiledFormulaSpec(target_symbol="test", expression=expr),
                        WorkedExampleTest(label="check", inputs=inputs, expected_output=float(expected)),
                    )
                    status = "PASS" if res.passed else "FAIL"
                    return ToolExecutionResult(
                        text_observation=f"{status}: computed={res.computed_output}, expected={res.expected_output} for expr='{expr}'"
                    )
                val = compile_and_eval_formula(expr, inputs)
                return ToolExecutionResult(text_observation=f"OK: computed={val} for expr='{expr}'")

            if tool_name == "verify_verbatim_quote":
                pno = int(args["page_number"])
                quote = str(args["quote"])
                page = self.store.get_page(self.pdf_sha256, pno)
                ok, found_page = verify_quote_on_pages(quote, {pno: page.raw_text})
                return ToolExecutionResult(
                    text_observation=f"VERIFIED on page {found_page}" if ok else f"NOT FOUND verbatim on page {pno}"
                )

            if tool_name == "lookup_global_context":
                kind = str(args.get("kind") or "time_clocks")
                if kind == "marks_targets":
                    payload = {"total": self.global_context.total_marks_target, "units": self.global_context.unit_marks_targets}
                elif kind == "reference_dictionaries":
                    payload = [b.model_dump() for b in self.global_context.reference_dictionaries]
                else:
                    payload = [t.model_dump() for t in self.global_context.time_clocks]
                return ToolExecutionResult(text_observation=json.dumps(payload, ensure_ascii=False)[:6000])

            if tool_name == "submit_section_contract":
                return ToolExecutionResult(
                    text_observation="Submission received for independent verification.",
                    submitted_payload=args,
                )

            return ToolExecutionResult(text_observation=f"ERROR: Unknown tool '{tool_name}'.")
        except (TemplatePerceptionError, MathEvalError, KeyError, ValueError, TypeError) as exc:
            return ToolExecutionResult(text_observation=f"ERROR in {tool_name}: {exc}")
