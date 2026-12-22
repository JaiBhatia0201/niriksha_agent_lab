from src.config import SandboxSettings
from src.contracts.section import TableOrFormBlueprint
from src.contracts.traces import OuterLoopFeedback, SectionExecutionTrace, ToolCallRecord


def test_default_settings_match_approved_muse_glimmer_30b_specs():
    cfg = SandboxSettings()
    assert cfg.LLM_MODEL == "muse-glimmer-1.5-30b"
    assert cfg.RUNPOD_CONTEXT_WINDOW == 262144
    assert cfg.RUNPOD_SAFE_PROMPT_CHARS == 90000
    assert cfg.RUNPOD_HARD_CAP_MAX_TOKENS == 32768
    assert cfg.RUNPOD_MAX_CONCURRENT_REQUESTS == 3
    assert cfg.RUNPOD_TIMEOUT_SECONDS == 300


def test_trace_records_tool_sequence_self_heal_and_merged_headers():
    bp = TableOrFormBlueprint.from_header_grid(
        table_id="A9",
        caption="Table No. A9",
        archetype="repeating_entity_table",
        header_rows=[["S.N.", "Dept", "CAY", "CAY"], ["S.N.", "Dept", "Prof", "Assoc"]],
    )
    assert [c.label for c in bp.leaf_columns] == ["S.N.", "Dept", "CAY - Prof", "CAY - Assoc"]

    trace = SectionExecutionTrace(section_code="5.3")
    trace.record_tool(ToolCallRecord(step=1, tool_name="detect_tables_docling", arguments={"page": 35}, result_summary="1 table"), round_index=1)
    trace.ensure_round(1).feedback = OuterLoopFeedback(round_index=1, passed=False, deterministic_errors=["Case 2 failed"])
    trace.record_tool(ToolCallRecord(step=1, tool_name="view_pdf_region_image", arguments={"page": 35}, had_image=True), round_index=2)
    trace.final_status = "VERIFIED"

    assert trace.tools_used == ["detect_tables_docling", "view_pdf_region_image"]
    assert trace.total_tool_calls == 2
    assert trace.self_healed is True
