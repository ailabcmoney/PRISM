"""nice 包裝：render 的 ffmpeg 以低優先權跑，搶 CPU 時讓路給 API。"""
from backend.render.proc import nice_cmd


def test_nice_cmd_prefixes_scheduling_priority():
    assert nice_cmd(["ffmpeg", "-y"]) == ["nice", "-n", "10", "ffmpeg", "-y"]
