from pygments.lexer import default
from pydantic import BaseModel, Field
from src.contracts.section import (
    CompiledFormulaSpec,
    LeafColumnSpec,
    MetaTableSpec,
    ScoringBracket,
    TableArchetype,
    TableOrFormBlueprint,
    VariableAndMathContract,
    VariableImportSpec,
)


class CompactTableWire(BaseModel):
    table_id: str
    caption: str = ""
    archetype: TableArchetype
    header_rows: list[list[str]]
    col_types: list[str] = Field(default_factory=list)
    continues_on_next_page: bool = False
    meta_table: MetaTableSpec | None = None


class TableCriticWire(BaseModel):
    ok: bool
    defect: list[str] = Field(default_factory=list)


class CompactFormulaWire(BaseModel):
    target_symbol: str
    expression: str
    brackets: list[ScoringBracket] = Field(default_factory=list)


class CompactMathWire(BaseModel):
    exports: list[str] = Field(default_factory=list)
    imports: list[str] = Field(default_factory=list)
    formulas: list[CompactFormulaWire] = Field(default_factory=list)


def expand_compact_table(wire: CompactTableWire, page_span: list[int]) -> TableOrFormBlueprint:
    col_count = max((len(row) for row in wire.header_rows), default=0)
    leaf_columns: list[LeafColumnSpec] = []
    for i in range(col_count):
        parts: list[str] = []
        for row in wire.header_rows:
            cell = row[i].strip() if i < len(row) else ""
            if cell and (not parts or parts[-1] != cell):
                parts.append(cell)
        col_type = wire.col_types[i] if i < len(wire.col_types) else "str"
        leaf_columns.append(
            LeafColumnSpec(index=i, label=" - ".join(parts) or f"col_{i}", data_type=col_type)
        )
    return TableOrFormBlueprint(
        table_id=wire.table_id,
        caption=wire.caption,
        archetype=wire.archetype,
        page_span=page_span,
        header_rows=wire.header_rows,
        leaf_columns=leaf_columns,
        meta_table=wire.meta_table,
    )


def expand_compact_math(wire: CompactMathWire) -> VariableAndMathContract:
    return VariableAndMathContract(
        exports_variables=wire.exports,
        imports_variables=[VariableImportSpec(symbol=s) for s in wire.imports],
        formulas=[
            CompiledFormulaSpec(
                target_symbol=f.target_symbol,
                expression=f.expression,
                brackets=f.brackets,
            )
            for f in wire.formulas
        ],
    )