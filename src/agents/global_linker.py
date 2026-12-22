"""Cross-section variable graph linker, marks audit, and conflict-safe multi-PDF bundle merger."""
from __future__ import annotations

import re
from src.contracts.common import GlobalFrameworkContext, VerificationIssue
from src.contracts.eligibility import EligibilityGateContract, EligibilityGateRule, FrameworkBundleContract
from src.contracts.section import SectionRequirementContract
from src.contracts.traces import SectionExecutionTrace

_REF_SEC_RE = re.compile(r"(?:section|table|sec\.?)\s+([A-Za-z]?\d+(?:\.\d+)*)", re.IGNORECASE)


def resolve_cross_section_variables(sections: list[SectionRequirementContract]) -> list[VerificationIssue]:
    """Link imports_variables to exports_variables (preserving subtle pairs like 5.1.S->RF vs 5.1.DS->RDF)."""
    issues: list[VerificationIssue] = []
    providers_by_symbol: dict[str, list[str]] = {}
    section_codes = {s.section_code for s in sections}

    for sec in sections:
        for sym in sec.math.exports_variables:
            providers_by_symbol.setdefault(sym.strip(), []).append(sec.section_code)

    for sec in sections:
        for imp in sec.math.imports_variables:
            if imp.provider_section_code and imp.provider_section_code in section_codes:
                continue
            # 1. Check explicit hint like "as per section 5.1"
            if imp.hint:
                m = _REF_SEC_RE.search(imp.hint)
                if m and m.group(1) in section_codes:
                    imp.provider_section_code = m.group(1)
                    continue
            # 2. Check unique or preceding exported symbol
            candidates = [c for c in providers_by_symbol.get(imp.symbol.strip(), []) if c != sec.section_code]
            if len(candidates) == 1:
                imp.provider_section_code = candidates[0]
            elif len(candidates) > 1:
                imp.provider_section_code = candidates[0]
                issues.append(
                    VerificationIssue(
                        code="AMBIGUOUS_VARIABLE_PROVIDER",
                        message=f"Variable '{imp.symbol}' in section {sec.section_code} exported by multiple sections {candidates}; linked to {candidates[0]}.",
                        severity="warning",
                    )
                )
    return issues


def merge_gate_rules(
    existing_rules: list[EligibilityGateRule],
    new_rules: list[EligibilityGateRule],
) -> tuple[list[EligibilityGateRule], list[VerificationIssue]]:
    """Merge eligibility gates across companion PDFs; flag conflicting expressions as NEEDS_HUMAN_REVIEW."""
    by_code: dict[str, EligibilityGateRule] = {r.rule_code: r.model_copy(deep=True) for r in existing_rules}
    merged_list: list[EligibilityGateRule] = list(by_code.values())
    issues: list[VerificationIssue] = []

    for rule in new_rules:
        if rule.rule_code not in by_code:
            cp = rule.model_copy(deep=True)
            by_code[cp.rule_code] = cp
            merged_list.append(cp)
            continue

        prev = by_code[rule.rule_code]
        norm_prev = "".join(prev.pass_expression.split())
        norm_new = "".join(rule.pass_expression.split())
        if norm_prev != norm_new:
            prev.verification_status = "NEEDS_HUMAN_REVIEW"
            conflict_copy = rule.model_copy(
                deep=True,
                update={"rule_code": f"{rule.rule_code}__CONFLICT", "verification_status": "NEEDS_HUMAN_REVIEW"},
            )
            merged_list.append(conflict_copy)
            issues.append(
                VerificationIssue(
                    code="CONFLICTING_GATE_RULE",
                    message=(
                        f"Conflicting threshold for '{rule.rule_code}': "
                        f"'{prev.pass_expression}' ({prev.provenance.pdf_filename} p.{prev.provenance.page_number}: \"{prev.provenance.verbatim_quote}\") "
                        f"vs '{rule.pass_expression}' ({rule.provenance.pdf_filename} p.{rule.provenance.page_number}: \"{rule.provenance.verbatim_quote}\")."
                    ),
                    severity="error",
                )
            )
    return merged_list, issues


def audit_marks_totals(
    context: GlobalFrameworkContext,
    sections: list[SectionRequirementContract],
) -> list[VerificationIssue]:
    """Check whether top-level criterion/section marks reconcile with GlobalFrameworkContext."""
    issues: list[VerificationIssue] = []
    if context.total_marks_target is None or not context.unit_marks_targets:
        return issues

    unit_sum = sum(context.unit_marks_targets.values())
    if abs(unit_sum - context.total_marks_target) > 0.5:
        issues.append(
            VerificationIssue(
                code="UNIT_MARKS_MISMATCH",
                message=f"Unit summary marks sum to {unit_sum}, expected {context.total_marks_target}.",
                severity="warning",
            )
        )
    return issues


def link_and_audit_bundle(
    *,
    context: GlobalFrameworkContext,
    sections: list[SectionRequirementContract],
    gates: list[EligibilityGateRule],
    traces: dict[str, SectionExecutionTrace] | None = None,
    source_files: list[str] | None = None,
) -> FrameworkBundleContract:
    var_issues = resolve_cross_section_variables(sections)
    deduped_gates, gate_issues = merge_gate_rules([], gates)
    marks_issues = audit_marks_totals(context, sections)
    return FrameworkBundleContract(
        context=context,
        source_files=list(source_files or []),
        sections=sections,
        eligibility=EligibilityGateContract(rules=deduped_gates),
        traces=dict(traces or {}),
        issues=[*var_issues, *gate_issues, *marks_issues],
    )


def merge_companion_into_bundle(
    existing: FrameworkBundleContract,
    *,
    companion_filename: str,
    companion_sections: list[SectionRequirementContract],
    companion_gates: list[EligibilityGateRule],
    companion_traces: dict[str, SectionExecutionTrace] | None = None,
) -> FrameworkBundleContract:
    existing_codes = {s.section_code for s in existing.sections}
    combined_sections = [
        *[s.model_copy(deep=True) for s in existing.sections],
        *[s.model_copy(deep=True) for s in companion_sections if s.section_code not in existing_codes],
    ]
    merged_gates, gate_issues = merge_gate_rules(existing.eligibility.rules, companion_gates)
    var_issues = resolve_cross_section_variables(combined_sections)
    combined_files = list(dict.fromkeys([*existing.source_files, companion_filename]))
    combined_traces = {**existing.traces, **(companion_traces or {})}
    return FrameworkBundleContract(
        context=existing.context,
        source_files=combined_files,
        sections=combined_sections,
        eligibility=EligibilityGateContract(rules=merged_gates),
        traces=combined_traces,
        issues=[*existing.issues, *var_issues, *gate_issues],
    )
