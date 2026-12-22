from pathlib import Path
import pytest
from src.contracts.common import GlobalFrameworkContext
from src.contracts.eligibility import FrameworkBundleContract
from src.contracts.section import SectionRequirementContract, SemanticEvidenceSpec
from src.contracts.traces import SectionExecutionTrace, ToolCallRecord
from src.evals.golden_schema import DeterministicEvalResult, JudgeRubricScores
from src.evals.runner import compute_final_case_pass, evaluate_bundle_against_golden, render_human_eval_scorecard_html
from tests.fixtures.make_companion_pq_pdf import build_nba_companion_pq_pdf


def test_failed_deterministic_or_tool_trace_blocks_pass_even_with_perfect_judge():
    det_fail = DeterministicEvalResult(
        tool_trace_pass=False,
        failure_reasons=["Expected view_pdf_region_image in trace for Section 5.3"],
    )
    perfect = JudgeRubricScores(
        relevance=5, correctness=5, faithfulness=5, helpfulness=5, hallucination_free=5, reasoning="Great"
    )
    assert compute_final_case_pass(det_fail, perfect, min_score=4) is False


@pytest.mark.asyncio
async def test_golden_eval_runner_and_html_scorecard_generation(tmp_path: Path):
    pq_pdf = build_nba_companion_pq_pdf(tmp_path / "companion_pq.pdf")
    assert pq_pdf.is_file()

    sec_2_2 = SectionRequirementContract(
        section_code="2.2",
        title="Quality of Student Capstone Project",
        marks=25.0,
        source_pages=[14],
        semantic_evidence=SemanticEvidenceSpec(
            intent_summary="Evaluate capstone project quality & PO/PSO alignment",
            expected_evidence_artifacts=["Capstone evaluation rubric sheets", "Working prototype review logs"],
            mandatory_dimensions=["Sustainability & ethics", "Prototype demonstration", "PO/PSO mapping"],
            entity_grain="PROJECT",
        ),
    )
    trace = SectionExecutionTrace(section_code="2.2", final_status="VERIFIED")
    trace.record_tool(ToolCallRecord(step=1, tool_name="submit_section_contract"))

    bundle = FrameworkBundleContract(
        context=GlobalFrameworkContext(framework_code="NBA_TEST"),
        sections=[sec_2_2],
        traces={"2.2": trace},
    )

    golden_subset = tmp_path / "golden_subset.json"
    golden_subset.write_text(
        '[{"case_id":"C1","category":"edge","section_code":"2.2","title":"Capstone","expected_behavior":"Rich checklist"},'
        '{"case_id":"C2","category":"out_of_scope","section_code":"ANNEXURE_I","title":"WK","expected_behavior":"Not fillable","forbidden_as_fillable":true}]',
        encoding="utf-8",
    )

    report = await evaluate_bundle_against_golden(bundle, golden_subset, judge_llm=None)
    assert report.total_cases == 2
    assert report.passed_cases == 2

    html_path = render_human_eval_scorecard_html(report, bundle, tmp_path / "scorecard.html")
    assert html_path.is_file()
    assert "PASS" in html_path.read_text(encoding="utf-8")
