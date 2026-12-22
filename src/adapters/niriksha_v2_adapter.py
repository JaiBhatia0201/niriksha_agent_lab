"""Deterministic drop-in adapter to EkamVistar_Niriksha's TemplateFieldSchema & PreQualifierRuleSetSchema."""
from __future__ import annotations

import re
from typing import Any

from src.contracts.eligibility import FrameworkBundleContract
from src.contracts.section import SectionRequirementContract, TableOrFormBlueprint


def _slug(code: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", code.lower()).strip("_")


def _table_structure_payload(tbl: TableOrFormBlueprint) -> dict[str, Any]:
    return {
        "table_id": tbl.table_id,
        "caption": tbl.caption,
        "archetype": tbl.archetype,
        "page_span": tbl.page_span,
        "bbox": tbl.bbox,
        "header_rows": tbl.header_rows,
        "expected_columns": [c.label for c in tbl.leaf_columns],
        "column_types": [c.data_type for c in tbl.leaf_columns],
        "fixed_rows": tbl.fixed_rows,
        "footer_rows": tbl.footer_rows,
        "meta_table": tbl.meta_table.model_dump() if tbl.meta_table else None,
    }


def _build_source_requirements(sec: SectionRequirementContract, tbl: TableOrFormBlueprint | None = None) -> dict[str, Any]:
    ev = sec.semantic_evidence
    req: dict[str, Any] = {
        "expected_doc_types": ev.expected_evidence_artifacts or [f"{sec.title} institutional records"],
        "intent_summary": ev.intent_summary,
        "mandatory_dimensions": ev.mandatory_dimensions,
        "entity_grain": ev.entity_grain,
        "required_time_window": ev.required_time_window,
        "scope_and_exclusion_rules": ev.scope_and_exclusion_rules,
    }
    if tbl is not None and tbl.leaf_columns:
        req["required_columns"] = [c.label for c in tbl.leaf_columns]
    return req


def to_niriksha_template_fields(bundle: FrameworkBundleContract) -> list[dict[str, Any]]:
    """Convert FrameworkBundleContract into Niriksha V2 TemplateFieldSchema dictionaries (eliminates booklet_cards.json)."""
    emitted: list[dict[str, Any]] = []
    known_keys: set[str] = set()

    for sec in bundle.sections:
        base_key = f"sec_{_slug(sec.section_code)}"
        parent_key = f"sec_{_slug(sec.parent_code)}" if sec.parent_code else None
        calc_rule = sec.math.model_dump(mode="json")

        if not sec.tables:
            known_keys.add(base_key)
            emitted.append({
                "section_code": sec.section_code,
                "field_key": base_key,
                "parent_field_key": parent_key if parent_key in known_keys else None,
                "label": sec.title,
                "question_text": sec.semantic_evidence.intent_summary or sec.title,
                "data_type": "narrative",
                "component_type": "narrative",
                "table_id": None,
                "marks": int(round(sec.marks)) if sec.marks is not None else None,
                "is_required": True,
                "help_text": "; ".join(sec.semantic_evidence.mandatory_dimensions[:6]) or sec.semantic_evidence.intent_summary,
                "source_requirements": _build_source_requirements(sec),
                "calculation_rule": calc_rule,
                "validation_schema": {
                    "exact_marks_float": sec.marks,
                    "source_pages": sec.source_pages,
                    "printed_caption_note": sec.printed_caption_note,
                    "verification_status": sec.verification_status,
                },
            })
            continue

        for idx, tbl in enumerate(sec.tables):
            fkey = base_key if len(sec.tables) == 1 else f"{base_key}__{_slug(tbl.table_id or f't{idx + 1}')}"
            known_keys.add(fkey)
            emitted.append({
                "section_code": sec.section_code,
                "field_key": fkey,
                "parent_field_key": parent_key if parent_key in known_keys else None,
                "label": tbl.caption or sec.title,
                "question_text": sec.semantic_evidence.intent_summary or tbl.caption or sec.title,
                "data_type": "table",
                "component_type": "table",
                "table_id": tbl.table_id,
                "marks": int(round(sec.marks)) if (sec.marks is not None and idx == 0) else None,
                "is_required": True,
                "help_text": "; ".join(sec.semantic_evidence.mandatory_dimensions[:6]) or sec.semantic_evidence.intent_summary,
                "source_requirements": _build_source_requirements(sec, tbl),
                "calculation_rule": calc_rule,
                "validation_schema": {
                    "exact_marks_float": sec.marks,
                    "source_pages": sec.source_pages,
                    "printed_caption_note": sec.printed_caption_note,
                    "verification_status": sec.verification_status,
                    "table_structure": _table_structure_payload(tbl),
                },
            })

    return emitted


def to_niriksha_pre_qualifier_pack(bundle: FrameworkBundleContract) -> dict[str, Any]:
    """Convert EligibilityGateContract into Niriksha's PreQualifierRuleSetSchema dictionary."""
    rules_out: list[dict[str, Any]] = []
    for idx, rule in enumerate(bundle.eligibility.rules, start=1):
        rules_out.append({
            "rule_code": rule.rule_code,
            "title": rule.title,
            "category": rule.category,
            "mandatory": rule.mandatory,
            "rule_type": "SIMPLEEVAL_EXPRESSION",
            "evaluation_formula": rule.pass_expression,
            "gap_expression": rule.gap_expression,
            "linked_variables": rule.linked_variables,
            "applicability_condition": {"expression": rule.applicability_condition} if rule.applicability_condition else {},
            "source_quote": rule.provenance.verbatim_quote,
            "page_number": rule.provenance.page_number,
            "official_pdf_ref": rule.provenance.model_dump(),
            "verification_status": rule.verification_status,
            "sort_order": idx,
        })
    return {
        "framework": bundle.context.framework_code,
        "version": "2.0",
        "rules": rules_out,
    }
