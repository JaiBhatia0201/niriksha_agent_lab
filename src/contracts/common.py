from typing import Literal
from pydantic import BaseModel, Field

VerificationStatus = Literal["VERIFIED", "NEEDS_HUMAN_REVIEW"]


class VerificationIssue(BaseModel):
    code: str
    message: str
    severity: Literal["warning", "error"] = "error"


class ProvenanceSpan(BaseModel):
    pdf_filename: str
    page_number: int
    verbatim_quote: str


class TimeClockSpec(BaseModel):
    code: str
    label: str
    meaning: str


class ReferenceKnowledgeBlock(BaseModel):
    block_code: str
    title: str
    content: str
    pages: list[int] = Field(default_factory=list)


class GlobalFrameworkContext(BaseModel):
    framework_code: str
    hierarchy_levels: list[str] = Field(default_factory=list)
    total_marks_target: float | None = None
    unit_marks_targets: dict[str, float] = Field(default_factory=dict)
    time_clocks: list[TimeClockSpec] = Field(default_factory=list)
    reference_dictionaries: list[ReferenceKnowledgeBlock] = Field(default_factory=list)