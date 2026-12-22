"""Execution trace models (Lecture 18 ToolTracker pattern) for debugging and AI Evals."""
from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class ToolCallRecord(BaseModel):
    step: int
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    result_summary: str = ""
    duration_ms: float = 0.0
    had_image: bool = False
    cached_duplicate: bool = False


class OuterLoopFeedback(BaseModel):
    round_index: int
    passed: bool
    deterministic_errors: list[str] = Field(default_factory=list)
    critic_errors: list[str] = Field(default_factory=list)
    suggested_next_tools: list[str] = Field(default_factory=list)


class LoopRoundRecord(BaseModel):
    round_index: int
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    feedback: OuterLoopFeedback | None = None
    latency_ms: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0


class SectionExecutionTrace(BaseModel):
    section_code: str
    rounds: list[LoopRoundRecord] = Field(default_factory=list)
    llm_calls_made: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    final_status: str = "PENDING"
    tool_calling_mode: str = "unknown"

    def ensure_round(self, round_index: int) -> LoopRoundRecord:
        for rnd in self.rounds:
            if rnd.round_index == round_index:
                return rnd
        rnd = LoopRoundRecord(round_index=round_index)
        self.rounds.append(rnd)
        return rnd

    def record_tool(self, call: ToolCallRecord, round_index: int = 1) -> None:
        self.ensure_round(round_index).tool_calls.append(call)

    def record_usage(self, usage: dict[str, Any], round_index: int = 1) -> None:
        pt = int(usage.get("prompt_tokens") or 0)
        ct = int(usage.get("completion_tokens") or 0)
        self.llm_calls_made += 1
        self.total_prompt_tokens += pt
        self.total_completion_tokens += ct
        rnd = self.ensure_round(round_index)
        rnd.prompt_tokens += pt
        rnd.completion_tokens += ct

    @property
    def tools_used(self) -> list[str]:
        return [c.tool_name for rnd in self.rounds for c in rnd.tool_calls]

    @property
    def total_tool_calls(self) -> int:
        return sum(len(rnd.tool_calls) for rnd in self.rounds)

    @property
    def self_healed(self) -> bool:
        return (
            len(self.rounds) >= 2
            and self.rounds[0].feedback is not None
            and not self.rounds[0].feedback.passed
            and self.final_status == "VERIFIED"
        )
