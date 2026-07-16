"""ffmpeg 子行程的共用包裝：以 nice 降排程優先權。

render 與 API 同機同容器。ffmpeg 刻意不設執行緒上限（單支輸出最快），
代價是 CPU 滿載時 API 會被搶（實測 render 高峰 CPU 98%）。
nice 讓 OS 在搶 CPU 時優先排 API/uvicorn——閒時 render 照樣全速。
"""
from __future__ import annotations

NICENESS = 10


def nice_cmd(cmd: list[str]) -> list[str]:
    return ["nice", "-n", str(NICENESS), *cmd]
