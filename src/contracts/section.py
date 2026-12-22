from typing import Literal
from pydantic import BaseModel, Field
from src.contracts.common import VerificationIssue, VerificationStatus

TableArchetype = Literal[
    "repeating_entity_table",
    "banded_repeating_table",
    "repeating_with_formula_footer",
    "fixed_variable_matrix",
    "structured_form_fields",
]

SectionScope = Literal["INSTITUTION", "DEPARTMENT", "PROGRAM", "ALLIED_CLUSTER"]


class SemanticEvidenceSpec(BaseModel):
    intent_summary: str = ""
    expected_evidence_artifacts: list[str] = Field(default_factory=list)
    mandatory_dimensions: list[str] = Field(default_factory=list)
    entity_grain: str = ""
    required_time_window: str = ""
    scope_and_exclusion_rules: list[str] = Field(default_factory=list)

class MetaTableSpec(BaseModel):
    dynamic_columns_from: str | None = None
    dynamic_row_groups_from: str | None = None
    repeat_table_instances_for: str | None = None


class LeafColumnSpec(BaseModel):
    index: int
    label: str
    data_type: str = "str"


class TableOrFormBlueprint(BaseModel):
    table_id: str
    caption: str = ""
    archetype: TableArchetype
    page_span: list[int] = Field(default_factory=list)
    header_rows: list[list[str]] = Field(default_factory=list)
    leaf_columns: list[LeafColumnSpec] = Field(default_factory=list)
    meta_table: MetaTableSpec | None = None


class ScoringBracket(BaseModel):
    label: str
    condition: str
    score: float


class CompiledFormulaSpec(BaseModel):
    target_symbol: str
    expression: str
    brackets: list[ScoringBracket] = Field(default_factory=list)


class WorkedExampleTest(BaseModel):
    label: str
    inputs: dict[str, float | int | bool]
    expected_output: float | bool
    computed_output: float | bool | None = None
    passed: bool | None = None


class VariableImportSpec(BaseModel):
    symbol: str
    provider_section_code: str | None = None
    hint: str | None = None


class VariableAndMathContract(BaseModel):
    exports_variables: list[str] = Field(default_factory=list)
    imports_variables: list[VariableImportSpec] = Field(default_factory=list)
    formulas: list[CompiledFormulaSpec] = Field(default_factory=list)
    worked_example_tests: list[WorkedExampleTest] = Field(default_factory=list)


class SectionRequirementContract(BaseModel):
    section_code: str
    parent_code: str | None = None
    title: str
    scope: SectionScope = "PROGRAM"
    marks: float | None = None
    source_pages: list[int] = Field(default_factory=list)
    printed_caption_note: str | None = None
    semantic_evidence: SemanticEvidenceSpec = Field(default_factory=SemanticEvidenceSpec)
    tables: list[TableOrFormBlueprint] = Field(default_factory=list)
    math: VariableAndMathContract = Field(default_factory=VariableAndMathContract)
    verification_status: VerificationStatus = "VERIFIED"
    attempts_used: int = 1
    unresolved_issues: list[VerificationIssue] = Field(default_factory=list)