"""Priority-2 LLM-as-a-Judge with explicit 1-5 Rubrics (Lecture 17 §5-6 & Lecture 18 §7B)."""
from __future__ import annotations

import json
from src.contracts.eligibility import FrameworkBundleContract
from src.evals.golden_schema import GoldenEvalCase, JudgeRubricScores
from src.gateway.runpod_client import AgentLLMProtocol

_JUDGE_SYSTEM_PROMPT = """You are an impartial AI Evaluation Judge grading an extracted Accreditation Requirement Contract.
Use ONLY the supplied Golden Expected Behavior, Source Context, and Actual Output.
Score each of the 5 metrics on an integer 1 to 5 scale (higher ALWAYS means better quality):

- relevance (1-5): 5 = Directly captures the exact section question & scope; 1 = Off-topic or generic boilerplate.
- correctness (1-5): 5 = Columns, variables, time windows, and formulas accurately reflect the section; 1 = Factually wrong.
- faithfulness (1-5): 5 = Every required item, formula, and exclusion is grounded in the source text; 1 = Contradicts or invents rules.
- helpfulness (1-5): 5 = Concrete, actionable expected_evidence_artifacts & mandatory_dimensions so a human coordinator or downstream agent immediately knows which files to pull from a single source pool (e.g., 'Capstone rubric register' = 5; dummy 'sec_2_2_evidence' = 1).
- hallucination_free (1-5): 5 = Zero fabricated numbers, zero leaked worked-example dummy rows, zero invented thresholds; 1 = Severe hallucination.
"""


async def judge_case_with_llm(
    case: GoldenEvalCase,
    bundle: FrameworkBundleContract,
    judge_llm: AgentLLMProtocol,
) -> JudgeRubricScores:
    sec = next((s for s in bundle.sections if s.section_code == case.section_code), None)
    trace = bundle.traces.get(case.section_code)
    actual_payload = {
        "section_found": sec.model_dump() if sec else None,
        "eligibility_rules": [r.model_dump() for r in bundle.eligibility.rules],
        "tools_used": trace.tools_used if trace else [],
    }
    scores, _ = await judge_llm.generate_structured(
        system_prompt=_JUDGE_SYSTEM_PROMPT,
        user_prompt=(
            f"Eval Case [{case.case_id}] ({case.category}): Section {case.section_code} - {case.title}\n"
            f"Expected Behavior:\n{case.expected_behavior}\n\n"
            f"Actual Agent Output & Trace:\n{json.dumps(actual_payload, ensure_ascii=False)[:18000]}"
        ),
        response_model=JudgeRubricScores,
        max_tokens=1536,
        temperature=0.0,
    )
    return scores
