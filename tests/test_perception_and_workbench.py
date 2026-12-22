from pathlib import Path
import pytest
from src.contracts.common import GlobalFrameworkContext
from src.contracts.traces import SectionExecutionTrace
from src.perception.pdf_cache import PerceptionStore, TemplatePerceptionError
from src.tools.workbench import AgentToolWorkbench

NBA_PDF = Path(r"D:\Jai\Projects\EKAMVISTAR\niriksha_agent_lab\real_samples\templates\2-SAR-UG-EG-T1_1 August 2024_revised_Format_20240801144723 (2) (1).pdf")


def test_detects_borderless_nba_tables_clamps_bboxes_and_tracks_traces(tmp_path: Path):
    store = PerceptionStore(cache_dir=tmp_path)
    sha = store.ingest_pdf(str(NBA_PDF), pages=[6, 29, 35], use_docling=False)
    wb = AgentToolWorkbench(
        pdf_sha256=sha,
        pdf_filename=NBA_PDF.name,
        store=store,
        global_context=GlobalFrameworkContext(framework_code="NBA"),
    )
    trace = SectionExecutionTrace(section_code="5.3")

    t6 = wb.execute("detect_tables_docling", {"page_number": 6}, trace)
    t29 = wb.execute("detect_tables_docling", {"page_number": 29}, trace)
    assert "Table No. A9" in t6.text_observation
    assert "Table No. 5A" in t29.text_observation

    img_res = wb.execute("view_pdf_region_image", {"page_number": 35, "bbox": [100, 100, 100, 100]}, trace)
    assert img_res.image_png is not None and img_res.image_png.startswith(b"\x89PNG")

    dup = wb.execute("detect_tables_docling", {"page_number": 6}, trace)
    assert dup.duplicate_skipped is True

    m_res = wb.execute(
        "test_formula_python",
        {"expression": "(1 + 1.2 + 0.36) * 12.5", "inputs": {}, "expected_output": 32.0},
        trace,
    )
    assert "PASS" in m_res.text_observation
    assert trace.tools_used == [
        "detect_tables_docling",
        "detect_tables_docling",
        "view_pdf_region_image",
        "detect_tables_docling",
        "test_formula_python",
    ]


def test_rejects_corrupt_pdf(tmp_path: Path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf")
    store = PerceptionStore(cache_dir=tmp_path)
    with pytest.raises(TemplatePerceptionError):
        store.ingest_pdf(str(bad))
