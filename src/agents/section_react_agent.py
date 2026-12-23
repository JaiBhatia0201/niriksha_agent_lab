"""Inner Loop (1. ACT): Autonomous tool-selecting ReAct Section Agent."""
from __future__ import annotations

import json
import logging
import time
from typing import Any

from src.agents.scout import SectionWindow
from src.contracts.common import ProvenanceSpan
from src.contracts.eligibility import EligibilityGateRule
from src.contracts.section import (
    CompiledFormulaSpec,
    MetaTableSpec,
    ReferenceExample,
    ScoringBracket,
    SectionRequirementContract,
    SemanticEvidenceSpec,
    TableOrFormBlueprint,
    VariableAndMathContract,
    VariableImportSpec,
    WorkedExampleTest,
)
from src.contracts.traces import OuterLoopFeedback, SectionExecutionTrace
from src.gateway.runpod_client import AgentLLMProtocol, build_multimodal_user_content
from src.tools.workbench import AgentToolWorkbench, tools_openai_schema

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """You are an autonomous Accreditation Template Intelligence Agent (Inner Loop: ACT).
Your goal: analyse ONE template section and produce an accurate, complete SectionRequirementContract (+ any explicitly printed EligibilityGateRules) by calling `submit_section_contract`.

AUTONOMOUS TOOL-SELECTION RULES:
1. Simple narrative-only sections (no 'Table No.' captions, no formulas/fractions):
   - Do NOT waste calls on image/table/math tools. Extract deep `semantic_evidence` directly from the pre-attached text (concrete real-world source artifacts needed from a college's single source pool, mandatory rubric dimensions, entity_grain, required_time_window, and exclusions) and call `submit_section_contract` immediately!
2. Sections with ANY table (ruled OR borderless 'Table No. ...') or 2D math/fractions:
   - Call `detect_tables_docling` and/or `view_pdf_region_image` on the section's pages so you capture exact multi-row merged headers (`header_rows`), borderless columns, and 2D stacked fractions (e.g. numerators above division bars like AF1/RF1).
   - Merged-header rule: ONLY repeat a spanning parent header over the exact child columns it visually covers (never repeat year sub-columns like CAYm1/CAYm2/CAYm3 onto unrelated columns such as S.N. or Course Name).
   - If a table or note might continue onto the next page, call `read_page_layout(end_page + 1)`.
   - Never treat 'Example for Table...' / 'Sample...' blocks as fillable tables — extract their numbers into `worked_example_tests` and preserve illustrative sample formatting in `reference_examples`!
3. Sections with formulas, caps, floors (e.g. `max(FS, N + N2)`), or step-brackets:
   - Compile formulas into clean Python expressions using only `min`, `max`, `round`, `abs`, `sum`, `avg`, arithmetic, and `a if cond else b`.
   - Preserve exact printed inequality bounds (`>=` vs `>` and `<=` vs `<`, e.g. `≥ 20` MUST be `>= 20`).
   - When a section has multiple formulas, set `formula_target` on each `worked_example_tests` item to the matching formula's `target_symbol`, and call `test_formula_python` BEFORE submitting!
4. Eligibility / Pre-Qualifier gates:
   - Only emit `eligibility_rules` if an explicit mandatory eligibility threshold/condition is printed on these pages, and verify the quote with `verify_verbatim_quote` first. NEVER invent rules from memory.

SCHEMA REQUIRED INSIDE `submit_section_contract`:
{
  "section_contract": {
    "scope": "INSTITUTION" | "DEPARTMENT" | "PROGRAM" | "ALLIED_CLUSTER",
    "marks": null or number (if printed in heading/text and not already given),
    "printed_caption_note": null or string (if official caption has a typo like Table 1.3.3.1 under 1.2.3),
    "semantic_evidence": {
      "intent_summary": "plain-English goal of section",
      "expected_evidence_artifacts": ["concrete college file/sheet 1", "concrete record 2"],
      "mandatory_dimensions": ["specific sub-point 1", "specific sub-point 2"],
      "entity_grain": "PROGRAM | COURSE | FACULTY_MEMBER | STUDENT_BATCH | PROJECT | LAB | FINANCIAL_HEAD | INSTITUTION",
      "required_time_window": "e.g. CAY, CAYm1, CAYm2 or CFYm1..CFYm3",
      "scope_and_exclusion_rules": ["explicit exclusion or anti-duplication rule"]
    },
    "tables": [
      {
        "table_id": "e.g. A9 or 5.3.1",
        "caption": "full caption",
        "archetype": "repeating_entity_table" | "banded_repeating_table" | "repeating_with_formula_footer" | "fixed_variable_matrix" | "structured_form_fields",
        "page_span": [6],
        "bbox": [x0, y0, x1, y1] or null,
        "header_rows": [["col1_parent", "col2_parent", ...], ["col1_leaf", "col2_leaf", ...]],
        "col_types": ["int", "str", "float", ...],
        "fixed_rows": ["row label 1", ...],
        "footer_rows": ["Total", "Average", ...],
        "meta_table": {"dynamic_columns_from": null, "dynamic_row_groups_from": null, "repeat_table_instances_for": null}
      }
    ],
    "reference_examples": [
      {"label": "Example for Table ...", "kind": "table_sample" | "narrative_sample" | "calculation_sample", "sample_text": "concise sample layout/row for format reference only", "source_pages": [33]}
    ],
    "math": {
      "exports_variables": ["N", "S", ...],
      "imports_variables": [{"symbol": "RF", "provider_section_code": "5.1", "hint": "RF = S/20"}],
      "formulas": [
        {
          "target_symbol": "cadre_marks",
          "expression": "0 if (AF1 == 0 and AF2 == 0) else min(25.0, ((AF1/RF1) + (AF2/RF2)*0.6 + (AF3/RF3)*0.4) * 12.5)",
          "brackets": [{"label": "< 15", "condition": "sfr < 15", "score": 30.0}]
        }
      ],
      "worked_example_tests": [
        {"label": "Case 1", "formula_target": "cadre_marks", "inputs": {"AF1": 1, "RF1": 1}, "expected_output": 25.0}
      ]
    }
  },
  "eligibility_rules": [
    {
      "rule_code": "PQ_...",
      "title": "...",
      "category": "GOVERNANCE | FACULTY | ADMISSIONS | REGULATORY",
      "mandatory": true,
      "linked_variables": ["..."],
      "pass_expression": "python boolean expr",
      "gap_expression": null,
      "applicability_condition": null,
      "page_number": 3,
      "verbatim_quote": "exact substring from page"
    }
  ]
}
"""


def _coerce_submission(
    window: SectionWindow,
    raw_payload: dict[str, Any],
    pdf_filename: str,
    round_index: int,
) -> tuple[SectionRequirementContract, list[EligibilityGateRule]]:
    sec_raw = raw_payload.get("section_contract") if isinstance(raw_payload.get("section_contract"), dict) else raw_payload
    ev_raw = sec_raw.get("semantic_evidence") or {}
    evidence = SemanticEvidenceSpec(
        intent_summary=str(ev_raw.get("intent_summary") or window.title),
        expected_evidence_artifacts=[str(x) for x in (ev_raw.get("expected_evidence_artifacts") or []) if str(x).strip()],
        mandatory_dimensions=[str(x) for x in (ev_raw.get("mandatory_dimensions") or []) if str(x).strip()],
        entity_grain=str(ev_raw.get("entity_grain") or "PROGRAM"),
        required_time_window=str(ev_raw.get("required_time_window") or ""),
        scope_and_exclusion_rules=[str(x) for x in (ev_raw.get("scope_and_exclusion_rules") or []) if str(x).strip()],
    )

    blueprints: list[TableOrFormBlueprint] = []
    for idx, tbl in enumerate(sec_raw.get("tables") or []):
        if not isinstance(tbl, dict):
            continue
        raw_headers = tbl.get("header_rows") or []
        header_rows = [[str(c) for c in row] for row in raw_headers if isinstance(row, list)]
        if not header_rows and isinstance(tbl.get("leaf_columns"), list):
            header_rows = [[str(c.get("label") if isinstance(c, dict) else c) for c in tbl["leaf_columns"]]]
        # Pad uneven header rows so parent merged headers span cleanly.
        width = max((len(r) for r in header_rows), default=0)
        padded_rows = [r + ([r[-1] if r else ""] * (width - len(r))) for r in header_rows]
        meta_raw = tbl.get("meta_table")
        meta = MetaTableSpec.model_validate(meta_raw) if isinstance(meta_raw, dict) else None
        arch = str(tbl.get("archetype") or "repeating_entity_table")
        if arch not in (
            "repeating_entity_table",
            "banded_repeating_table",
            "repeating_with_formula_footer",
            "fixed_variable_matrix",
            "structured_form_fields",
        ):
            arch = "repeating_entity_table"
        blueprints.append(
            TableOrFormBlueprint.from_header_grid(
                table_id=str(tbl.get("table_id") or f"{window.section_code}_T{idx + 1}"),
                caption=str(tbl.get("caption") or ""),
                archetype=arch,  # type: ignore[arg-type]
                header_rows=padded_rows,
                col_types=[str(t) for t in (tbl.get("col_types") or [])],
                page_span=[int(p) for p in (tbl.get("page_span") or list(range(window.start_page, window.end_page + 1)))],
                bbox=[float(v) for v in tbl["bbox"]] if isinstance(tbl.get("bbox"), list) and len(tbl["bbox"]) == 4 else None,
                fixed_rows=[str(r) for r in (tbl.get("fixed_rows") or [])],
                footer_rows=[str(r) for r in (tbl.get("footer_rows") or [])],
                meta_table=meta,
            )
        )

    math_raw = sec_raw.get("math") or {}
    imports: list[VariableImportSpec] = []
    for imp in math_raw.get("imports_variables") or []:
        if isinstance(imp, str):
            imports.append(VariableImportSpec(symbol=imp))
        elif isinstance(imp, dict) and imp.get("symbol"):
            imports.append(
                VariableImportSpec(
                    symbol=str(imp["symbol"]),
                    provider_section_code=imp.get("provider_section_code"),
                    hint=imp.get("hint"),
                )
            )
    formulas: list[CompiledFormulaSpec] = []
    for f in math_raw.get("formulas") or []:
        if isinstance(f, dict) and f.get("target_symbol") and f.get("expression"):
            brackets = [
                ScoringBracket.model_validate(b)
                for b in (f.get("brackets") or [])
                if isinstance(b, dict) and "condition" in b and "score" in b
            ]
            formulas.append(
                CompiledFormulaSpec(
                    target_symbol=str(f["target_symbol"]),
                    expression=str(f["expression"]),
                    brackets=brackets,
                )
            )
    examples: list[WorkedExampleTest] = []
    for ex in math_raw.get("worked_example_tests") or []:
        if not isinstance(ex, dict) or not isinstance(ex.get("inputs"), dict):
            continue
        expected = ex.get("expected_output")
        if isinstance(expected, str):
            try:
                expected = float(expected.strip().rstrip("%"))
            except ValueError:
                continue
        if not isinstance(expected, (int, float, bool)):
            continue
        clean_inputs: dict[str, float | int | bool] = {}
        for k, v in ex["inputs"].items():
            if isinstance(v, (int, float, bool)):
                clean_inputs[str(k)] = v
            elif isinstance(v, str):
                try:
                    clean_inputs[str(k)] = float(v.strip().rstrip("%"))
                except ValueError:
                    continue
        if clean_inputs:
            examples.append(
                WorkedExampleTest(
                    label=str(ex.get("label") or "Worked Example"),
                    formula_target=str(ex["formula_target"]) if ex.get("formula_target") else None,
                    inputs=clean_inputs,
                    expected_output=expected,
                )
            )

    ref_examples: list[ReferenceExample] = []
    for rex in sec_raw.get("reference_examples") or []:
        if not isinstance(rex, dict) or not str(rex.get("sample_text") or "").strip():
            continue
        kind_val = str(rex.get("kind") or "table_sample")
        if kind_val not in ("table_sample", "narrative_sample", "calculation_sample"):
            kind_val = "table_sample"
        ref_examples.append(
            ReferenceExample(
                label=str(rex.get("label") or "Reference Example"),
                kind=kind_val,  # type: ignore[arg-type]
                sample_text=str(rex["sample_text"]).strip()[:2000],
                source_pages=[int(p) for p in (rex.get("source_pages") or [window.start_page]) if isinstance(p, (int, float))],
            )
        )

    marks_val = window.marks
    if marks_val is None and isinstance(sec_raw.get("marks"), (int, float)):
        marks_val = float(sec_raw["marks"])

    scope_val = str(sec_raw.get("scope") or ("INSTITUTION" if window.section_code.startswith("A.") else "PROGRAM"))
    if scope_val not in ("INSTITUTION", "DEPARTMENT", "PROGRAM", "ALLIED_CLUSTER"):
        scope_val = "PROGRAM"

    contract = SectionRequirementContract(
        section_code=window.section_code,
        parent_code=window.parent_code,
        title=window.title,
        scope=scope_val,  # type: ignore[arg-type]
        marks=marks_val,
        source_pages=list(range(window.start_page, window.end_page + 1)),
        printed_caption_note=sec_raw.get("printed_caption_note"),
        semantic_evidence=evidence,
        tables=blueprints,
        reference_examples=ref_examples,
        math=VariableAndMathContract(
            exports_variables=[str(v) for v in (math_raw.get("exports_variables") or [])],
            imports_variables=imports,
            formulas=formulas,
            worked_example_tests=examples,
        ),
        attempts_used=round_index,
    )

    gates: list[EligibilityGateRule] = []
    for idx, g in enumerate(raw_payload.get("eligibility_rules") or []):
        if not isinstance(g, dict) or not g.get("pass_expression") or not g.get("verbatim_quote"):
            continue
        gates.append(
            EligibilityGateRule(
                rule_code=str(g.get("rule_code") or f"PQ_{window.section_code}_{idx + 1}"),
                title=str(g.get("title") or g.get("rule_code") or "Eligibility Gate"),
                category=str(g.get("category") or "GENERAL"),
                mandatory=bool(g.get("mandatory", True)),
                linked_variables=[str(v) for v in (g.get("linked_variables") or [])],
                pass_expression=str(g["pass_expression"]),
                gap_expression=g.get("gap_expression"),
                applicability_condition=g.get("applicability_condition"),
                provenance=ProvenanceSpan(
                    pdf_filename=pdf_filename,
                    page_number=int(g.get("page_number") or window.start_page),
                    verbatim_quote=str(g["verbatim_quote"]),
                ),
            )
        )
    return contract, gates


async def run_inner_react_round(
    *,
    window: SectionWindow,
    workbench: AgentToolWorkbench,
    llm: AgentLLMProtocol,
    trace: SectionExecutionTrace,
    round_index: int = 1,
    prior_feedback: OuterLoopFeedback | None = None,
    max_tool_steps: int = 10,
) -> tuple[SectionRequirementContract | None, list[EligibilityGateRule]]:
    """Run 1..max_tool_steps autonomous tool turns until submit_section_contract is invoked."""
    t0 = time.perf_counter()
    workbench.reset_dedup_cache()

    feedback_block = ""
    if prior_feedback is not None:
        all_defects = [*prior_feedback.deterministic_errors, *prior_feedback.critic_errors]
        feedback_block = (
            f"\n\n=== OUTER CRITIC FEEDBACK FROM ROUND {prior_feedback.round_index} (MUST FIX!) ===\n"
            + "\n".join(f"- {err}" for err in all_defects)
            + f"\nSuggested tools to inspect before re-submitting: {prior_feedback.suggested_next_tools}\n"
        )

    container_note = (
        "\nNOTE: This is a parent summary heading — its child sub-sections own their own tables and formulas; "
        "extract high-level summary intent here and do NOT duplicate child tables or child formulas.\n"
        if window.is_container_parent
        else ""
    )
    user_brief = (
        f"Section Code: {window.section_code} | Title: {window.title} | Marks: {window.marks}\n"
        f"Pages: {window.start_page}..{window.end_page} | "
        f"Table Captions Spotted: {window.table_captions_seen or 'none'} | "
        f"Has Worked Examples: {window.has_worked_examples} | "
        f"Eligibility Candidate: {window.is_eligibility_candidate}{container_note}\n\n"
        f"--- PRE-ATTACHED SECTION TEXT ---\n{window.initial_text[:18000]}"
        f"{feedback_block}"
    )

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": user_brief},
    ]
    schema = tools_openai_schema()

    for step_idx in range(max_tool_steps):
        decision = await llm.next_agent_step(messages=messages, tools_schema=schema, max_tokens=6144)
        trace.tool_calling_mode = decision.mode
        trace.record_usage(decision.usage, round_index=round_index)

        if decision.action == "final_answer":
            if decision.final_payload:
                contract, gates = _coerce_submission(window, decision.final_payload, workbench.pdf_filename, round_index)
                trace.ensure_round(round_index).latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                return contract, gates
            messages.append({"role": "assistant", "content": decision.thought or "Ready to submit."})
            messages.append({
                "role": "user",
                "content": "Call `submit_section_contract` with the complete JSON payload now.",
            })
            continue

        t_name = decision.tool_name or ""
        t_args = decision.tool_args or {}
        res = workbench.execute(t_name, t_args, trace, round_index=round_index)

        if t_name == "submit_section_contract" and res.submitted_payload is not None:
            try:
                contract, gates = _coerce_submission(window, res.submitted_payload, workbench.pdf_filename, round_index)
                trace.ensure_round(round_index).latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                return contract, gates
            except Exception as exc:
                messages.append({"role": "assistant", "content": "Calling submit_section_contract(...)"})
                messages.append({
                    "role": "user",
                    "content": f"[Submission Validation Error]: {exc}\nFix the invalid field types and call `submit_section_contract` again.",
                })
                continue

        # Append compact assistant step + multimodal/text tool observation back into message list.
        messages.append({
            "role": "assistant",
            "content": f"Calling {t_name}({json.dumps(t_args, default=str)[:400]})",
        })
        obs_text = f"[Tool Result: {t_name}]\n{res.text_observation}"
        if step_idx == max_tool_steps - 2:
            obs_text += "\n\n[SYSTEM NOTICE: 1 step remaining — call `submit_section_contract` next!]"
        messages.append({
            "role": "user",
            "content": build_multimodal_user_content(obs_text, [res.image_png] if res.image_png else None),
        })

    trace.ensure_round(round_index).latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return None, []
