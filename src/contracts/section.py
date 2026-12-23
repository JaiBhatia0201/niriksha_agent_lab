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
    bbox: list[float] | None = None
    header_rows: list[list[str]] = Field(default_factory=list)
    leaf_columns: list[LeafColumnSpec] = Field(default_factory=list)
    fixed_rows: list[str] = Field(default_factory=list)
    footer_rows: list[str] = Field(default_factory=list)
    meta_table: MetaTableSpec | None = None

    @classmethod
    def from_header_grid(
        cls,
        *,
        table_id: str,
        caption: str = "",
        archetype: TableArchetype = "repeating_entity_table",
        header_rows: list[list[str]],
        col_types: list[str] | None = None,
        page_span: list[int] | None = None,
        bbox: list[float] | None = None,
        fixed_rows: list[str] | None = None,
        footer_rows: list[str] | None = None,
        meta_table: MetaTableSpec | None = None,
    ) -> "TableOrFormBlueprint":
        """Expand a multi-row merged header grid into typed flattened leaf columns."""
        col_count = max((len(row) for row in header_rows), default=0)
        leaf_columns: list[LeafColumnSpec] = []
        types = col_types or []
        for idx in range(col_count):
            parts: list[str] = []
            for row in header_rows:
                cell = row[idx].strip() if idx < len(row) else ""
                if cell and (not parts or parts[-1].lower() != cell.lower()):
                    parts.append(cell)
            col_type = types[idx] if idx < len(types) else "str"
            leaf_columns.append(
                LeafColumnSpec(index=idx, label=" - ".join(parts) or f"col_{idx}", data_type=col_type)
            )
        return cls(
            table_id=table_id,
            caption=caption,
            archetype=archetype,
            page_span=list(page_span or []),
            bbox=list(bbox) if bbox else None,
            header_rows=header_rows,
            leaf_columns=leaf_columns,
            fixed_rows=list(fixed_rows or []),
            footer_rows=list(footer_rows or []),
            meta_table=meta_table,
        )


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
    formula_target: str | None = None
    inputs: dict[str, float | int | bool]
    expected_output: float | bool
    computed_output: float | bool | None = None
    passed: bool | None = None


class ReferenceExample(BaseModel):
    """Illustrative sample table/row/calculation from the template (FORMAT REFERENCE ONLY — never copy numbers)."""

    label: str
    kind: Literal["table_sample", "narrative_sample", "calculation_sample"] = "table_sample"
    sample_text: str
    source_pages: list[int] = Field(default_factory=list)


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
    reference_examples: list[ReferenceExample] = Field(default_factory=list)
    math: VariableAndMathContract = Field(default_factory=VariableAndMathContract)
    verification_status: VerificationStatus = "VERIFIED"
    attempts_used: int = 1
    unresolved_issues: list[VerificationIssue] = Field(default_factory=list)