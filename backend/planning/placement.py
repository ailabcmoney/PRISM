"""貼圖智慧版位：抽該貼圖對應的來源幀 → LLM 挑九宮格 → 寫回 x/y。

任何一步失敗一律降級（保留原位 + warning），不弄壞 clip。
中上（標題）、正下（字幕）為保留區，貼圖不放。
"""
from __future__ import annotations

import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from backend.catalog.stickers import load_stickers
from backend.domain.clip import Clip, StickerItem
from backend.domain.timeline import build_spans, program_to_source

PlaceLLM = Callable[[bytes, str], str]  # (jpg_bytes, sticker_desc) -> 九宮格名稱

STICKER_ZONES = {"左上", "右上", "左中", "正中", "右中", "左下", "右下"}
ZONE_XY: dict[str, tuple[float, float]] = {
    "左上": (22.0, 18.0), "中上": (50.0, 14.0), "右上": (74.0, 18.0),
    "左中": (20.0, 50.0), "正中": (50.0, 50.0), "右中": (74.0, 50.0),
    "左下": (22.0, 80.0), "正下": (50.0, 84.0), "右下": (74.0, 80.0),
}

PLACE_SYSTEM = "你是短影音版面助手，替直式(9:16)畫面決定貼圖位置。"
PLACE_USER = (
    "這是一張 9:16 直式影片畫面(1080x1920)。要放一個貼圖：{desc}。\n"
    "用九宮格思考，從這 7 格挑一格（避開人臉、構圖自然）："
    "左上/右上/左中/正中/右中/左下/右下。\n"
    "注意：中上已有標題、正下已有字幕，兩處都不要放。\n"
    '只回 JSON：{{"zone":"...","reason":"..."}}'
)


def _extract_frame(video: Path, src_t: float, out: Path) -> Path | None:
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", f"{src_t:.3f}", "-i", str(video),
             "-frames:v", "1", "-vf", "scale=512:-1", "-q:v", "3", str(out)],
            check=True, capture_output=True,
        )
    except (subprocess.CalledProcessError, OSError):
        return None
    return out if out.exists() else None


def _sticker_items(clip: Clip):
    for t in clip.tracks:
        if t.kind == "sticker":
            return t.items
    return []


def place_stickers(clip: Clip, video: Path, place: PlaceLLM) -> list[str]:
    """就地調整 clip 內貼圖 x/y。回 warnings。任何一步失敗 → 保留原位。"""
    items = _sticker_items(clip)
    if not items:
        return []
    spans = build_spans(clip.segments)
    catalog = {s.id: (s.name, s.category) for s in load_stickers()}
    warnings: list[str] = []

    with tempfile.TemporaryDirectory() as td:
        for i, item in enumerate(items):
            assert isinstance(item, StickerItem)
            src_t = program_to_source(spans, item.start)
            if src_t is None:
                warnings.append(f"貼圖 {item.asset_id} 的時間點超出範圍，維持原位")
                continue
            frame = _extract_frame(video, src_t, Path(td) / f"f{i}.jpg")
            if frame is None:
                warnings.append(f"貼圖 {item.asset_id} 抽幀失敗，維持原位")
                continue
            name, category = catalog.get(item.asset_id, (item.asset_id, "貼圖"))
            try:
                zone = place(frame.read_bytes(), f"{name}（{category}）").strip()
            except Exception as exc:  # LLM 失敗不擋出片
                warnings.append(
                    f"貼圖 {item.asset_id} 版位判斷失敗（{type(exc).__name__}），維持原位"
                )
                continue
            if zone not in STICKER_ZONES:
                warnings.append(f"貼圖 {item.asset_id} 版位回傳無效值「{zone}」，維持原位")
                continue
            item.x, item.y = ZONE_XY[zone]
    return warnings


def make_gateway_placer(model: str | None = None) -> PlaceLLM:
    """production 用：包 GatewayLLM.complete_json_vision，回傳 zone 字串。lazy 建 client。"""
    llm = None

    def place(jpg: bytes, desc: str) -> str:
        nonlocal llm
        if llm is None:
            from backend.llm.client import GatewayLLM

            llm = GatewayLLM(model=model)
        result = llm.complete_json_vision(PLACE_SYSTEM, PLACE_USER.format(desc=desc), jpg)
        return str(result.get("zone", "")).strip()

    return place
