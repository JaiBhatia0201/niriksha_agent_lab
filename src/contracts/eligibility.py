from pydantic import BaseModel, Field
from src.contracts.common import (
    GlobalFrameworkContext,
    ProvenanceSpan,
    VerificationStatus,
    VerificationIssue,
)
from src.contracts.section import SectionRequirementContract
from src.contracts.traces import SectionExecutionTrace


class EligibilityGateRule(BaseModel):
    rule_code: str
    title: str
    category: str = "GENERAL"
    mandatory: bool = True
    linked_variables: list[str] = Field(default_factory=list)
    pass_expression: str
    gap_expression: str | None = None
    applicability_condition: str | None = None
    provenance: ProvenanceSpan
    verification_status: VerificationStatus = "VERIFIED"


class EligibilityGateContract(BaseModel):
    rules: list[EligibilityGateRule] = Field(default_factory=list)


class FrameworkBundleContract(BaseModel):
    context: GlobalFrameworkContext
    source_files: list[str] = Field(default_factory=list)
    sections: list[SectionRequirementContract] = Field(default_factory=list)
    eligibility: EligibilityGateContract = Field(default_factory=EligibilityGateContract)
    traces: dict[str, SectionExecutionTrace] = Field(default_factory=dict)
    issues: list[VerificationIssue] = Field(default_factory=list)