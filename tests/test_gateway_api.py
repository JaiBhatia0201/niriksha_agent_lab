from pathlib import Path
from fastapi.testclient import TestClient
from src.api import create_app


def test_gateway_studio_ui_health_preview_and_formula_endpoints(tmp_path: Path):
    app = create_app(data_dir=tmp_path)
    client = TestClient(app)

    home = client.get("/")
    assert home.status_code == 200
    assert "Document Gateway Studio" in home.text

    health = client.get("/api/health").json()
    assert health["model"] == "muse-glimmer-1.5-30b"

    fx = client.post("/api/formula/test", json={"expression": "min(25, (1/1 + (4/2)*0.6 + (8/9)*0.4)*12.5)", "inputs": {}}).json()
    assert fx["ok"] is True and fx["result"] == 25.0

    # Test real NBA PDF Stage 0 Preview mode (0 LLM calls) on Pages 6, 14, 35.
    res = client.post("/api/bundles/ingest", data={"use_sample_nba": "true", "page_range": "6,14,35", "mode": "preview"})
    assert res.status_code == 200
    fw = res.json()["bundle"]["context"]["framework_code"]
    assert len(res.json()["bundle"]["sections"]) >= 1

    img = client.get(f"/api/bundles/{fw}/pages/6/image")
    assert img.status_code == 200 and img.headers["content-type"] == "image/png"

    boxes = client.get(f"/api/bundles/{fw}/pages/6/boxes").json()
    assert len(boxes["tables"]) >= 1
