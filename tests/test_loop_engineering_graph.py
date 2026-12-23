from pathlib import Path
from typing import Any, TypeVar
import pytest
from pydantic import BaseModel

from src.agents.critic_harness import run_deterministic_goal_checks
from src.agents.loop_graph import load_valid_checkpoint, run_section_loop_engineered, save_checkpoint
from src.agents.scout import SectionWindow
from src.contracts.common import GlobalFrameworkContext
from src.contracts.section import SectionRequirementContract, SemanticEvidenceSpec
from src.gateway.runpod_client import AgentStepDecision
from src.perception.pdf_cache import PerceptionStore

NBA_PDF = Path(r"D:\Jai\Projects\EKAMVISTAR\niriksha_agent_lab\real_samples\templates\2-SAR-UG-EG-T1_1 August 2024_revised_Format_20240801144723 (2) (1).pdf")
T = TypeVar("T", bound=BaseModel)


def test_deterministic_goal_check_flags_missed_table_and_dummy_placeholder():
    win = SectionWindow(
        section_code="A.9",
        parent_code="PART_A",
        title="Faculty Members",
        node_kind="FILLABLE_SECTION",
        start_page=6,
        end_page=6,
        initial_text="Table No. A9: No. of faculty members",
        table_captions_seen=["Table No. A9: No. of faculty members"],
    )
    bad = SectionRequirementContract(
        section_code="A.9",
        title="Faculty Members",
        source_pages=[6],
        semantic_evidence=SemanticEvidenceSpec(
            intent_summary="Faculty counts",
            expected_evidence_artifacts=["sec_a_9_evidence"],
            mandatory_dimensions=["Counts by designation"],
        ),
        tables=[],
    )
    errors, suggested = run_deterministic_goal_checks(win, bad, gates=[], page_texts={6: win.initial_text})
    assert any("Placeholder artifact" in e for e in errors)
    assert any("Table No. A9" in e for e in errors)
    assert "detect_tables_docling" in suggested


def test_checkpoint_invalidated_on_pdf_sha_change(tmp_path: Path):
    cp = tmp_path / "sec_5_3.json"
    save_checkpoint(cp, pdf_sha256="sha_v1", schema_version="2.1", payload={"verified": True})
    assert load_valid_checkpoint(cp, pdf_sha256="sha_v1", schema_version="2.1") == {"verified": True}
    assert load_valid_checkpoint(cp, pdf_sha256="sha_v2", schema_version="2.1") is None


def test_coerce_submission_skips_non_numeric_text_worked_examples():
    from src.agents.section_react_agent import _coerce_submission

    win = SectionWindow(section_code="A.8", title="Programs", start_page=4, end_page=5)
    contract, _ = _coerce_submission(
        win,
        {
            "section_contract": {
                "semantic_evidence": {"intent_summary": "List of programs"},
                "math": {
                    "worked_example_tests": [
                        {
                            "label": "Example Table A8.1",
                            "inputs": {"department": "Computer Science and Engineering", "program": "BE (CSE)"},
                            "expected_output": "BE (CSE)",
                        }
                    ]
                },
            }
        },
        "nba.pdf",
        1,
    )
    assert contract.math.worked_example_tests == []


class _SelfHealingMockLLM:
    """Simulates Round 1 missing /RF1 on Page 35, Observe catching Case 2 failure, and Round 2 using tools to self-heal."""

    def __init__(self) -> None:
        self.turn = 0

    async def generate_structured(self, *, response_model: type[T], **kwargs: Any) -> tuple[T, dict[str, int]]:
        return response_model.model_validate({"passed": True, "defects": [], "suggested_tools": []}), {"prompt_tokens": 50, "completion_tokens": 10}

    async def next_agent_step(self, *, messages: list[dict[str, Any]], tools_schema: list[dict[str, Any]], **kwargs: Any) -> AgentStepDecision:
        self.turn += 1
        # Round 1 Turn 1: Agent submits broken 1D text formula without dividing by RF1/RF2/RF3
        if self.turn == 1:
            return AgentStepDecision(
                thought="Submitting first draft without checking image",
                action="call_tool",
                tool_name="submit_section_contract",
                tool_args={
                    "section_contract": {
                        "semantic_evidence": {
                            "intent_summary": "Faculty cadre proportion across CAY..CAYm2",
                            "expected_evidence_artifacts": ["AICTE faculty roster with cadre dates"],
                            "mandatory_dimensions": ["Professors, Associate, Assistant available vs required"],
                            "entity_grain": "DEPARTMENT",
                        },
                        "tables": [{
                            "table_id": "5.3.1",
                            "caption": "Table No.5.3.1: Faculty cadre proportion details.",
                            "archetype": "fixed_variable_matrix",
                            "header_rows": [["Year", "RF1", "AF1", "RF2", "AF2", "RF3", "AF3"]],
                        }],
                        "math": {
                            "formulas": [{"target_symbol": "cadre_marks", "expression": "(AF1 + AF2*0.6 + AF3*0.4) * 12.5"}],
                            "worked_example_tests": [{
                                "label": "Half Cadre Check",
                                "inputs": {"AF1": 1, "RF1": 2, "AF2": 1, "RF2": 2, "AF3": 1, "RF3": 2},
                                "expected_output": 12.5,
                            }],
                        },
                    }
                },
                usage={"prompt_tokens": 100, "completion_tokens": 80},
            )
        # Round 2 Turn 1: Agent reads Critic feedback and inspects the page image
        if self.turn == 2:
            return AgentStepDecision(
                thought="Critic showed Case 2 failed; let me visually inspect Page 35 fraction",
                action="call_tool",
                tool_name="view_pdf_region_image",
                tool_args={"page_number": 35},
                usage={"prompt_tokens": 120, "completion_tokens": 30},
            )
        # Round 2 Turn 2: Agent tests corrected 2D fraction with cap in Python
        if self.turn == 3:
            return AgentStepDecision(
                thought="Testing corrected 2D fraction with 25-mark cap",
                action="call_tool",
                tool_name="test_formula_python",
                tool_args={
                    "expression": "0 if (AF1 == 0 and AF2 == 0) else min(25.0, ((AF1/RF1) + (AF2/RF2)*0.6 + (AF3/RF3)*0.4) * 12.5)",
                    "inputs": {"AF1": 1, "RF1": 1, "AF2": 4, "RF2": 2, "AF3": 8, "RF3": 9},
                    "expected_output": 25.0,
                },
                usage={"prompt_tokens": 140, "completion_tokens": 40},
            )
        # Round 2 Turn 3: Agent submits verified contract
        return AgentStepDecision(
            thought="Formula test passed! Submitting verified contract.",
            action="call_tool",
            tool_name="submit_section_contract",
            tool_args={
                "section_contract": {
                    "semantic_evidence": {
                        "intent_summary": "Faculty cadre proportion across CAY..CAYm2",
                        "expected_evidence_artifacts": ["AICTE faculty roster with cadre dates"],
                        "mandatory_dimensions": ["Professors, Associate, Assistant available vs required"],
                        "entity_grain": "DEPARTMENT",
                    },
                    "tables": [{
                        "table_id": "5.3.1",
                        "caption": "Table No.5.3.1: Faculty cadre proportion details.",
                        "archetype": "fixed_variable_matrix",
                        "header_rows": [["Year", "RF1", "AF1", "RF2", "AF2", "RF3", "AF3"]],
                    }],
                    "math": {
                        "formulas": [{
                            "target_symbol": "cadre_marks",
                            "expression": "0 if (AF1 == 0 and AF2 == 0) else min(25.0, ((AF1/RF1) + (AF2/RF2)*0.6 + (AF3/RF3)*0.4) * 12.5)",
                        }],
                        "worked_example_tests": [{
                            "label": "Half Cadre Check",
                            "inputs": {"AF1": 1, "RF1": 2, "AF2": 1, "RF2": 2, "AF3": 1, "RF3": 2},
                            "expected_output": 12.5,
                        }],
                    },
                }
            },
            usage={"prompt_tokens": 160, "completion_tokens": 80},
        )


@pytest.mark.asyncio
async def test_langgraph_dual_loop_self_heals_page35_2d_fraction(tmp_path: Path):
    store = PerceptionStore(cache_dir=tmp_path / "cache")
    sha = store.ingest_pdf(str(NBA_PDF), pages=[35])
    win = SectionWindow(
        section_code="5.3",
        parent_code="5",
        title="Faculty Cadre Proportion",
        marks=25.0,
        start_page=35,
        end_page=35,
        initial_text=store.get_page(sha, 35).raw_text,
        table_captions_seen=["Table No.5.3.1: Faculty cadre proportion details."],
        has_worked_examples=True,
    )
    contract, _, trace = await run_section_loop_engineered(
        window=win,
        pdf_sha256=sha,
        pdf_filename=NBA_PDF.name,
        global_context=GlobalFrameworkContext(framework_code="NBA"),
        store=store,
        llm=_SelfHealingMockLLM(),
        checkpoint_dir=tmp_path / "cp",
    )
    assert contract.verification_status == "VERIFIED"
    assert contract.attempts_used == 2
    assert trace.self_healed is True
    assert "view_pdf_region_image" in trace.tools_used
    assert "test_formula_python" in trace.tools_used


def test_multi_formula_worked_examples_match_their_own_formula():
    from src.contracts.section import CompiledFormulaSpec, SemanticEvidenceSpec, VariableAndMathContract, WorkedExampleTest

    win = SectionWindow(section_code="5.2", title="Faculty Qualification", marks=25.0, start_page=34, end_page=34)
    cand = SectionRequirementContract(
        section_code="5.2",
        title="Faculty Qualification",
        marks=25.0,
        source_pages=[34],
        semantic_evidence=SemanticEvidenceSpec(
            intent_summary="Compute FQI across 3 years",
            expected_evidence_artifacts=["Faculty qualification roster"],
            mandatory_dimensions=["PhD count X", "MTech count Y", "RF"],
        ),
        math=VariableAndMathContract(
            formulas=[
                CompiledFormulaSpec(target_symbol="FQI", expression="2.5 * ((10 * X + 4 * Y) / RF)"),
                CompiledFormulaSpec(target_symbol="Avg_FQI", expression="(FQI1 + FQI2 + FQI3) / 3"),
            ],
            worked_example_tests=[
                WorkedExampleTest(label="Single-year FQI", inputs={"X": 10, "Y": 10, "RF": 20}, expected_output=17.5),
                WorkedExampleTest(label="3-year Average", inputs={"FQI1": 15.0, "FQI2": 18.0, "FQI3": 21.0}, expected_output=18.0),
            ],
        ),
    )
    errors, _ = run_deterministic_goal_checks(win, cand, gates=[], page_texts={34: ""})
    assert errors == []
    assert all(ex.passed for ex in cand.math.worked_example_tests)


def test_coerce_submission_extracts_reference_examples_and_marks_fallback():
    from src.agents.section_react_agent import _coerce_submission

    win = SectionWindow(section_code="7.2", title="Additional Facilities", marks=None, start_page=46, end_page=46)
    contract, _ = _coerce_submission(
        win,
        {
            "section_contract": {
                "marks": 10,
                "semantic_evidence": {
                    "intent_summary": "List additional lab facilities",
                    "expected_evidence_artifacts": ["Lab purchase invoices"],
                    "mandatory_dimensions": ["Facility details"],
                },
                "reference_examples": [
                    {
                        "label": "Example for Table 5.1.2",
                        "kind": "table_sample",
                        "sample_text": "UG1: B=120, C=120, D=120 -> S1=2357",
                        "source_pages": [33],
                    }
                ],
            }
        },
        "sar.pdf",
        1,
    )
    assert contract.marks == 10.0
    assert len(contract.reference_examples) == 1
    assert contract.reference_examples[0].label == "Example for Table 5.1.2"


@pytest.mark.asyncio
async def test_scout_captures_criterion_intros_annexures_declaration_and_rejects_bogus_codes(tmp_path: Path):
    from src.agents.scout import run_document_scout

    store = PerceptionStore(cache_dir=tmp_path / "cache")
    sha = store.ingest_pdf(str(NBA_PDF))
    ctx, windows = await run_document_scout(sha, store, llm=None)
    fillable_codes = [w.section_code for w in windows if w.node_kind == "FILLABLE_SECTION"]
    assert "96.67" not in fillable_codes
    assert "PAGE_1" not in fillable_codes
    assert len(fillable_codes) == len(set(fillable_codes))
    assert "4" in fillable_codes and "5" in fillable_codes and "DECLARATION" in fillable_codes
    annex_codes = [r.block_code for r in ctx.reference_dictionaries]
    assert annex_codes == ["ANNEXURE_I", "ANNEXURE_II", "ANNEXURE_III"]
