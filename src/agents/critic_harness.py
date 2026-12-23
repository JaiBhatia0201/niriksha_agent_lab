"""Outer Loop (2. OBSERVE & 3. DECIDE): Deterministic Python Invariants + Independent Multimodal Critic."""
from __future__ import annotations

import ast
import json
import re
from pydantic import BaseModel, Field

from src.agents.scout import SectionWindow
from src.contracts.eligibility import EligibilityGateRule
from src.contracts.section import CompiledFormulaSpec, SectionRequirementContract, WorkedExampleTest
from src.contracts.traces import OuterLoopFeedback, SectionExecutionTrace
from src.gateway.runpod_client import AgentLLMProtocol
from src.tools.math_sandbox import MathEvalError, run_worked_example, validate_formula_ast
from src.tools.quote_verifier import verify_quote_on_pages
from src.tools.workbench import AgentToolWorkbench

_DUMMY_EVIDENCE_RE = re.compile(r"^sec_[a-z0-9_]+_evidence$|^academic_audit_record$", re.IGNORECASE)
_BUILTIN_NAMES = {"min", "max", "round", "abs", "sum", "avg", "True", "False"}


def _formula_variables(expression: str) -> set[str]:
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError:
        return set()
    return {node.id for node in ast.walk(tree) if isinstance(node, ast.Name) and node.id not in _BUILTIN_NAMES}


def _evaluate_example_against_formulas(
    formulas: list[CompiledFormulaSpec],
    ex: WorkedExampleTest,
) -> tuple[CompiledFormulaSpec, WorkedExampleTest]:
    """Match each worked example to its own formula (by target_symbol or matching input variables)."""
    if ex.formula_target:
        for f in formulas:
            if f.target_symbol == ex.formula_target:
                return f, run_worked_example(f, ex)

    input_keys = set(ex.inputs.keys())
    compatible = [f for f in formulas if (vars_ := _formula_variables(f.expression)) and vars_.issubset(input_keys)]
    candidates = compatible or formulas

    best_pair: tuple[CompiledFormulaSpec, WorkedExampleTest] | None = None
    for f in candidates:
        tested = run_worked_example(f, ex)
        if tested.passed:
            return f, tested
        if best_pair is None:
            best_pair = (f, tested)
    return best_pair or (formulas[-1], run_worked_example(formulas[-1], ex))


class _CriticReviewWire(BaseModel):
    passed: bool
    defects: list[str] = Field(default_factory=list)
    suggested_tools: list[str] = Field(default_factory=list)


def run_deterministic_goal_checks(
    window: SectionWindow,
    candidate: SectionRequirementContract | None,
    gates: list[EligibilityGateRule],
    page_texts: dict[int, str],
) -> tuple[list[str], list[str]]:
    """Priority-1 zero-LLM checks: catch missing tables, dummy requirements, broken math, or ungrounded quotes."""
    errors: list[str] = []
    suggested_tools: list[str] = []

    def suggest(tool: str) -> None:
        if tool not in suggested_tools:
            suggested_tools.append(tool)

    if candidate is None:
        return ["Agent did not call submit_section_contract before step limit."], ["submit_section_contract"]

    # 1. Semantic evidence completeness (no dummy Niriksha placeholders allowed!).
    ev = candidate.semantic_evidence
    if not ev.intent_summary.strip():
        errors.append("semantic_evidence.intent_summary is empty.")
    if not ev.expected_evidence_artifacts:
        errors.append("semantic_evidence.expected_evidence_artifacts is empty — specify concrete college files/records needed.")
    for art in ev.expected_evidence_artifacts:
        if _DUMMY_EVIDENCE_RE.match(art.strip()):
            errors.append(f"Placeholder artifact '{art}' is forbidden — name real institutional records.")
    if not ev.mandatory_dimensions:
        errors.append("semantic_evidence.mandatory_dimensions is empty — list required rubric points/questions.")

    # 2. Non-example table captions seen on the page MUST have extracted table blueprints.
    non_example_captions = [c for c in window.table_captions_seen if not c.lower().startswith("example")]
    if non_example_captions and not candidate.tables:
        errors.append(
            f"Section contains printed table caption(s) {non_example_captions}, but `tables` is empty."
        )
        suggest("detect_tables_docling")
        suggest("view_pdf_region_image")

    # 3. Table blueprint structural integrity & worked-example leakage check.
    for tbl in candidate.tables:
        if tbl.caption.strip().lower().startswith("example for"):
            errors.append(
                f"Worked example table '{tbl.caption}' must NOT be emitted as a fillable table; move its data into worked_example_tests."
            )
        if not tbl.leaf_columns:
            errors.append(f"Table '{tbl.table_id}' has 0 leaf_columns.")
            suggest("view_pdf_region_image")
        if tbl.header_rows:
            widths = {len(r) for r in tbl.header_rows}
            if len(widths) > 1 or (0 in widths):
                errors.append(
                    f"Table '{tbl.table_id}' header_rows have inconsistent widths {sorted(widths)}; pad merged parent headers evenly."
                )
                suggest("view_pdf_region_image")

    # 4. Formula AST & Worked-Example execution checks (simpleeval).
    for formula in candidate.math.formulas:
        try:
            validate_formula_ast(formula.expression)
        except MathEvalError as exc:
            errors.append(f"Formula '{formula.target_symbol}' failed Python AST validation: {exc}")
            suggest("test_formula_python")

    if candidate.math.worked_example_tests and candidate.math.formulas:
        updated_examples = []
        for ex in candidate.math.worked_example_tests:
            matched_formula, tested = _evaluate_example_against_formulas(candidate.math.formulas, ex)
            updated_examples.append(tested)
            if not tested.passed:
                errors.append(
                    f"Worked example '{ex.label}' FAILED against formula '{matched_formula.target_symbol} = {matched_formula.expression}': "
                    f"computed={tested.computed_output} vs expected={ex.expected_output}. "
                    "Inspect visual 2D fractions, caps, or floor overrides!"
                )
                suggest("view_pdf_region_image")
                suggest("test_formula_python")
        candidate.math.worked_example_tests = updated_examples

    # 5. Verbatim quote grounding on EligibilityGateRules.
    for gate in gates:
        try:
            validate_formula_ast(gate.pass_expression)
        except MathEvalError as exc:
            errors.append(f"Eligibility rule '{gate.rule_code}' has invalid pass_expression: {exc}")
        ok, matched_page = verify_quote_on_pages(gate.provenance.verbatim_quote, page_texts)
        if not ok:
            errors.append(
                f"Eligibility rule '{gate.rule_code}' quote '{gate.provenance.verbatim_quote[:80]}' "
                "was NOT found verbatim on the section pages. Drop ungrounded rules or quote exact text."
            )
            suggest("verify_verbatim_quote")
        elif matched_page is not None:
            gate.provenance.page_number = matched_page

    return errors, suggested_tools


def _is_complex_section(window: SectionWindow, candidate: SectionRequirementContract) -> bool:
    return bool(
        window.table_captions_seen
        or candidate.tables
        or candidate.math.formulas
        or window.has_worked_examples
    )


async def verify_section_goal(
    *,
    window: SectionWindow,
    candidate: SectionRequirementContract | None,
    gates: list[EligibilityGateRule],
    workbench: AgentToolWorkbench,
    llm: AgentLLMProtocol | None,
    round_index: int,
    trace: SectionExecutionTrace | None = None,
    run_llm_critic: bool = True,
) -> OuterLoopFeedback:
    """Run Gate A (deterministic Python) first; run Gate B (Multimodal Critic) only on complex sections when Gate A passes."""
    page_texts = {
        p: workbench.store.get_page(workbench.pdf_sha256, p).raw_text
        for p in range(window.start_page, window.end_page + 1)
    }
    det_errors, suggested_tools = run_deterministic_goal_checks(window, candidate, gates, page_texts)

    # Fast exit: if deterministic code already found concrete errors, don't burn an extra Critic LLM call!
    if det_errors or candidate is None:
        return OuterLoopFeedback(
            round_index=round_index,
            passed=False,
            deterministic_errors=det_errors,
            critic_errors=[],
            suggested_next_tools=suggested_tools,
        )

    critic_errors: list[str] = []
    if run_llm_critic and llm is not None and _is_complex_section(window, candidate):
        page_png = workbench.store.render_crop_png(workbench.pdf_sha256, window.start_page)
        review, usage = await llm.generate_structured(
            system_prompt=(
                "You are an Adversarial Accreditation Template Critic (Outer Loop: OBSERVE). "
                "Compare the candidate extracted contract against the original PDF page image and text. "
                "Flag ONLY real factual/structural defects: missing table columns, broken merged parent->child headers, "
                "missed division bars in 2D fractions, missed floor/cap/exclusion notes, or leaked worked-example tables. "
                "If accurate and complete, return passed=true and defects=[]."
            ),
            user_prompt=(
                f"Section {window.section_code}: {window.title}\n"
                f"Original Text:\n{window.initial_text[:12000]}\n\n"
                f"Candidate Extracted Contract:\n{json.dumps(candidate.model_dump(), ensure_ascii=False)[:14000]}"
            ),
            response_model=_CriticReviewWire,
            images_png=[page_png],
            max_tokens=2048,
        )
        if trace is not None:
            trace.record_usage(usage, round_index=round_index)
        if not review.passed and review.defects:
            critic_errors.extend(review.defects)
            for t in review.suggested_tools:
                if t not in suggested_tools:
                    suggested_tools.append(t)

    passed = not det_errors and not critic_errors
    return OuterLoopFeedback(
        round_index=round_index,
        passed=passed,
        deterministic_errors=det_errors,
        critic_errors=critic_errors,
        suggested_next_tools=suggested_tools,
    )
