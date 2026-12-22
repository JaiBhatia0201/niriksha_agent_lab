"""Lecture 17 & 18 AI Evaluation schemas (4-class Golden Dataset + Deterministic + 5-Rubric Judge)."""
from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

EvalCategory = Literal["normal", "edge", "out_of_scope", "adversarial"]


class GoldenEvalCase(BaseModel):
    case_id: str
    category: EvalCategory
    section_code: str
    title: str
    expected_behavior: str
    expected_leaf_columns: int | None = None
    expected_tools_any_of: list[str] = Field(default_factory=list)
    forbidden_as_fillable: bool = False
    must_pass_worked_example: bool = False
    forbidden_ungrounded_rule_substring: str | None = None


class DeterministicEvalResult(BaseModel):
    schema_pass: bool = True
    columns_pass: bool = True
    math_pass: bool = True
    quote_pass: bool = True
    tool_trace_pass: bool = True
    scope_pass: bool = True
    failure_reasons: list[str] = Field(default_factory=list)

    @property
    def passed(self) -> bool:
        return (
            self.schema_pass
            and self.columns_pass
            and self.math_pass
            and self.quote_pass
            and self.tool_trace_pass
            and self.scope_pass
            and not self.failure_reasons
        )


class JudgeRubricScores(BaseModel):
    relevance: int = Field(ge=1, le=5)
    correctness: int = Field(ge=1, le=5)
    faithfulness: int = Field(ge=1, le=5)
    helpfulness: int = Field(ge=1, le=5)
    hallucination_free: int = Field(ge=1, le=5)
    reasoning: str = ""

    def min_score(self) -> int:
        return min(
            self.relevance,
            self.correctness,
            self.faithfulness,
            self.helpfulness,
            self.hallucination_free,
        )


class CaseEvalReport(BaseModel):
    case_id: str
    category: EvalCategory
    section_code: str
    deterministic: DeterministicEvalResult
    judge: JudgeRubricScores | None = None
    final_pass: bool
    self_healed: bool = False
    tools_used: list[str] = Field(default_factory=list)


class SuiteEvalReport(BaseModel):
    framework_code: str
    total_cases: int
    passed_cases: int
    pass_rate: float
    avg_helpfulness: float = 0.0
    cases: list[CaseEvalReport] = Field(default_factory=list)
