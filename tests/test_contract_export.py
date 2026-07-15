import json
from pathlib import Path

from backend.api.contract import export_openapi

CONTRACT = Path(__file__).parent.parent / "contracts" / "openapi" / "prism-backend-v1.json"


def test_contract_is_up_to_date():
    """API 改了但契約沒重新匯出 → 這個測試會擋下來。"""
    assert CONTRACT.read_text(encoding="utf-8") == export_openapi(), (
        "契約過期了。跑："
        "uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json"
    )


def test_contract_has_the_catalogs_endpoint():
    schema = json.loads(CONTRACT.read_text(encoding="utf-8"))
    assert "/api/catalogs" in schema["paths"]
    assert "/api/health" in schema["paths"]


def test_contract_exposes_camel_case_fields():
    """契約是前後端的介面。欄位必須是 camelCase，否則前端接不上。"""
    schema = json.loads(CONTRACT.read_text(encoding="utf-8"))
    props = schema["components"]["schemas"]["FilterAsset"]["properties"]
    assert "cssFilter" in props
    assert "thumbnailUrl" in props
    assert "needsOverlay" in props
    assert "css_filter" not in props  # 不得洩漏 python 的 snake_case


def test_contract_has_no_legacy_batch_or_job_models():
    """舊契約的 batch/job/variant/SSE 模型全數作廢，不得殘留。"""
    raw = CONTRACT.read_text(encoding="utf-8")
    for legacy in ("GenerationBatch", "VariantJob", "AnalysisRun", "resync_required"):
        assert legacy not in raw


def test_contract_has_the_2b_endpoints():
    schema = json.loads(CONTRACT.read_text(encoding="utf-8"))
    for path in (
        "/api/sessions",
        "/api/sessions/{session_id}",
        "/api/sessions/{session_id}/process",
        "/api/sessions/{session_id}/clips",
        "/api/sessions/{session_id}/source",
        "/api/streamers",
        "/api/streamers/{streamer_id}/sessions",
        "/api/clips/{clip_id}",
        "/api/jobs/{job_id}",
    ):
        assert path in schema["paths"], f"契約缺少 {path}"


def test_contract_has_the_render_endpoints():
    schema = json.loads(CONTRACT.read_text(encoding="utf-8"))
    assert "/api/clips/{clip_id}/render" in schema["paths"]
    assert "/api/clips/{clip_id}/video" in schema["paths"]


def test_contract_streamer_session_fields_are_camel_case():
    schema = json.loads(CONTRACT.read_text(encoding="utf-8"))
    session = schema["components"]["schemas"]["Session"]["properties"]
    assert {"streamerId", "durationSec", "commentCount", "highlightCount"} <= set(session)
    assert "streamer_id" not in session
