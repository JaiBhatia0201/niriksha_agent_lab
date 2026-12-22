"""Priority-1 Deterministic Code & Trace Evaluators (Lecture 17 §4 & Lecture 18 §7A)."""
from __future__ import annotations

from src.contracts.eligibility import FrameworkBundleContract
from src.evals.golden_schema import DeterministicEvalResult, GoldenEvalCase


def evaluate_case_deterministically(
    case: GoldenEvalCase,
    bundle: FrameworkBundleContract,
) -> DeterministicEvalResult:
    reasons: list[str] = []
    sec = next((s for s in bundle.sections if s.section_code == case.section_code), None)
    trace = bundle.traces.get(case.section_code)

    # Out-of-scope blocks (Annexures / Worked Examples) MUST NOT appear as fillable sections.
    if case.forbidden_as_fillable:
        if sec is not None:
            reasons.append(f"Out-of-scope block '{case.section_code}' leaked into fillable sections.")
            return DeterministicEvalResult(scope_pass=False, failure_reasons=reasons)
        return DeterministicEvalResult()

    # Adversarial trap: check that ungrounded external rules were NOT hallucinated.
    if case.forbidden_ungrounded_rule_substring:
        needle = case.forbidden_ungrounded_rule_substring.lower()
        leaked = [
            r.rule_code
            for r in bundle.eligibility.rules
            if needle in f"{r.title} {r.pass_expression} {r.provenance.verbatim_quote}".lower()
        ]
        if leaked:
            reasons.append(f"Hallucinated ungrounded eligibility rule(s): {leaked}")
            return DeterministicEvalResult(quote_pass=False, failure_reasons=reasons)
        if sec is None:
            return DeterministicEvalResult()

    if sec is None:
        return DeterministicEvalResult(
            schema_pass=False,
            failure_reasons=[f"Expected fillable section '{case.section_code}' not found in bundle."],
        )

    schema_pass = bool(
        sec.semantic_evidence.intent_summary.strip()
        and sec.semantic_evidence.expected_evidence_artifacts
        and sec.semantic_evidence.mandatory_dimensions
    )
    if not schema_pass:
        reasons.append("Incomplete semantic_evidence (missing intent, artifacts, or mandatory_dimensions).")

    columns_pass = True
    if case.expected_leaf_columns is not None:
        actual_cols = len(sec.tables[0].leaf_columns) if sec.tables else 0
        if actual_cols != case.expected_leaf_columns:
            columns_pass = False
            reasons.append(f"Expected {case.expected_leaf_columns} leaf columns, got {actual_cols}.")

    math_pass = True
    if case.must_pass_worked_example:
        if not sec.math.formulas or not sec.math.worked_example_tests:
            math_pass = False
            reasons.append("Expected compiled formula + worked_example_tests, but missing.")
        elif not all(ex.passed for ex in sec.math.worked_example_tests):
            math_pass = False
            reasons.append("One or more worked_example_tests failed execution.")

    tool_trace_pass = True
    if case.expected_tools_any_of:
        used = set(trace.tools_used if trace else [])
        if not (used & set(case.expected_tools_any_of)):
            tool_trace_pass = False
            reasons.append(
                f"Expected agent trace to include at least one of {case.expected_tools_any_of}, used={sorted(used)}."
            )

    return DeterministicEvalResult(
        schema_pass=schema_pass,
        columns_pass=columns_pass,
        math_pass=math_pass,
        quote_pass=True,
        tool_trace_pass=tool_trace_pass,
        scope_pass=True,
        failure_reasons=reasons,
    )
