from src.contracts.wires import CompactTableWire, expand_compact_table


def test_expand_compact_merged_header_table_preserves_parent_child_columns():
    wire = CompactTableWire(
        table_id="A9",
        caption="Table No. A9: No. of faculty members",
        archetype="repeating_entity_table",
        header_rows=[
            ["S.N.", "Department", "CAY", "CAY", "CAYm1", "CAYm1"],
            ["S.N.", "Department", "Professors", "Assoc Prof", "Professors", "Assoc Prof"],
        ],
        col_types=["int", "str", "int", "int", "int", "int"],
    )
    bp = expand_compact_table(wire, page_span=[6])
    assert [c.label for c in bp.leaf_columns] == [
        "S.N.",
        "Department",
        "CAY - Professors",
        "CAY - Assoc Prof",
        "CAYm1 - Professors",
        "CAYm1 - Assoc Prof",
    ]
    assert bp.archetype == "repeating_entity_table"