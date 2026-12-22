from pathlib import Path
from src.agents.scout import build_deterministic_section_windows
from src.perception.pdf_cache import PerceptionStore

NBA_PDF = Path(r"D:\Jai\Projects\EKAMVISTAR\niriksha_agent_lab\real_samples\templates\2-SAR-UG-EG-T1_1 August 2024_revised_Format_20240801144723 (2) (1).pdf")


def test_scout_maps_1000_marks_sections_official_typo_and_annexures(tmp_path: Path):
    store = PerceptionStore(cache_dir=tmp_path)
    sha = store.ingest_pdf(str(NBA_PDF), pages=[2, 3, 8, 11, 14, 18, 19, 35, 55, 58])
    windows, marks_summary = build_deterministic_section_windows(sha, store)
    by_code = {w.section_code: w for w in windows}

    assert marks_summary["total"] == 1000.0
    assert "1.2.3" in by_code
    assert any("1.3.3.1" in cap for cap in by_code["1.2.3"].table_captions_seen)
    assert "2.2" in by_code
    assert any(w.node_kind == "REFERENCE_ANNEXURE" for w in windows)
