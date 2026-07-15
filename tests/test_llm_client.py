import pytest

from backend.llm.client import FakeLLM


def test_fake_llm_returns_queued_responses():
    llm = FakeLLM([{"a": 1}, {"b": 2}])
    assert llm.complete_json("sys", "u1") == {"a": 1}
    assert llm.complete_json("sys", "u2") == {"b": 2}


def test_fake_llm_records_calls():
    """測試要能斷言 prompt 的內容（例如「不得包含 bgm」）。"""
    llm = FakeLLM([{"ok": True}])
    llm.complete_json("你是導演", "逐字稿…")
    assert llm.calls == [("你是導演", "逐字稿…")]


def test_fake_llm_runs_out():
    llm = FakeLLM([{"a": 1}])
    llm.complete_json("s", "u")
    with pytest.raises(AssertionError, match="FakeLLM 的回應用完了"):
        llm.complete_json("s", "u")


@pytest.mark.gateway
def test_real_gateway_returns_json():
    """真的打公司 gateway。用 -m gateway 才會跑（預設跳過，避免測試依賴網路）。"""
    from backend.llm.client import GatewayLLM

    out = GatewayLLM().complete_json("你只回 JSON。", '回傳 {"ok": true}')
    assert out.get("ok") is True


@pytest.mark.gateway
def test_gateway_vision_reads_image(tmp_path):
    """真打 gateway 的 vision。用 -m gateway 才會跑。"""
    import subprocess

    from backend.llm.client import GatewayLLM

    jpg = tmp_path / "x.jpg"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=64x64:d=1",
         "-frames:v", "1", str(jpg)],
        check=True,
    )
    out = GatewayLLM().complete_json_vision(
        "你只回 JSON。", '這張圖主要是什麼顏色？回 {"color":"..."}', jpg.read_bytes()
    )
    assert isinstance(out, dict) and out
