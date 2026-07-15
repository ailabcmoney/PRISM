"""ClipPlan → 多軌 Clip。

這是「LLM 不直接控制 ffmpeg」原則的關鍵一步：Director 只吐一份簡單的導演腳本
（segments / style / title / highlight_words / overlay_cues），轉成前端要的多軌
時間軸是 deterministic code 的工作。

Anri 的輸出已經內建了跟我們一樣的兩個時間座標系：
    segments[].start/end  → 來源時間  → VideoSegment.src_start/src_end
    overlay_cues[].t      → 成品時間  → TrackItem.start
所以 mapping 是直接的，不需要重新計算座標。

軌道順序：tracks[0] 是螢幕最上層（前端型別註解）。文字在最上面。
"""

from __future__ import annotations

from collections.abc import Sequence

from backend.asr.models import AnnotatedTranscript
from backend.domain.clip import (
    Clip,
    FilterItem,
    StickerItem,
    TextItem,
    TextStyle,
    Track,
    VfxItem,
    VideoSegment,
)
from backend.domain.timeline import program_duration
from backend.ingest.events import AudienceEvent
from backend.planning.models import ClipPlan
from backend.planning.subtitles import derive_subtitle_items
from backend.planning.tighten import tighten_ranges

# style → 標題用的花字模板（一個 style 一個家族的代表支）
STYLE_TO_TEMPLATE: dict[str, str] = {
    "funny": "baofxiao-01-slam",  # 爆笑大字報·砸落
    "touching": "jinju-01-fade",  # 金句抽暗·淡入
    "music": "ktv-01-wipe",  # KTV逐字·掃色
    "theme": "biaoti-01-namecard",  # 開場標題·名片
    "hype": "retie-01-speedline",  # 熱血賽事·速度線
}

# style → 全片濾鏡。theme（知識、觀點）不套 —— 自然的畫面比較可信。
STYLE_TO_FILTER: dict[str, str | None] = {
    "funny": "color-01-vivid",  # 鮮豔
    "touching": "color-04-jp-fresh",  # 日系清新
    "music": "color-03-cyber-neon",  # 賽博霓虹
    "theme": None,
    "hype": "color-05-hk-rich",  # 港片濃烈
}

TITLE_Y = 15.0  # 標題在畫面上方
TITLE_X = 50.0
TITLE_START = 0.5
TITLE_DURATION = 3.0
TITLE_FONT_SIZE = 72
TITLE_MAX_CHARS = 14  # 花字模板文字框放得下的上限


def _fit_title(text: str) -> str:
    """花字模板不換行、字級固定，長標題會爆版 → 截到上限、超過去尾加「…」。"""
    return text if len(text) <= TITLE_MAX_CHARS else text[: TITLE_MAX_CHARS - 1] + "…"


def _signal_label(plan: ClipPlan) -> str:
    """把訊號證據濃縮成前端時間軸上顯示的短標籤。"""
    signals = {e.signal for e in plan.source_window.evidence}
    if "singing" in signals:
        return "唱歌"
    if "content_llm" in signals:
        return "內容"
    if "keyword_density" in signals:
        return "爆笑"
    if "chat_velocity" in signals:
        return "聊天爆量"
    return "候選"


def plan_to_clip(
    plan: ClipPlan,
    transcript: AnnotatedTranscript,
    clip_id: str,
    session_id: str,
    *,
    events: Sequence[AudienceEvent] = (),
    duration_sec: float = 0.0,
) -> Clip:
    evidence_detail = (
        plan.source_window.evidence[0].detail if plan.source_window.evidence else ""
    )
    label = _signal_label(plan)

    # 去留白：把粗略區間切成緊湊有聲片段（段內硬切、原段落邊界保留 fade）
    groups = tighten_ranges(plan.segments, transcript, events, duration_sec)
    segments: list[VideoSegment] = []
    for gi, group in enumerate(groups):
        is_last_group = gi == len(groups) - 1
        for pi, (a, b) in enumerate(group):
            fade = (pi == len(group) - 1) and not is_last_group  # 場景邊界才 fade
            segments.append(
                VideoSegment(
                    id=f"seg{len(segments)}",
                    src_start=a,
                    src_end=b,
                    transition_out=("淡入淡出" if fade else None),
                    score=plan.source_window.score,
                    signal_label=label,
                    trig_user="",
                    trig_text=evidence_detail,
                )
            )
    total = program_duration(segments)

    # ── text track：標題（花字）+ 逐句字幕（純文字 + 重點字）
    title = TextItem(
        id="title",
        kind="text",
        start=TITLE_START,
        end=min(TITLE_START + TITLE_DURATION, total),
        text=_fit_title(plan.title),
        x=TITLE_X,
        y=TITLE_Y,
        style=TextStyle(template_id=STYLE_TO_TEMPLATE[plan.style], font_size=TITLE_FONT_SIZE),
        spans=[],  # 有模板時 spans 會失效（設計 §8.2），所以標題不放重點字
    )
    subtitles = derive_subtitle_items(transcript, segments, plan.highlight_words)

    # ── sticker / vfx track：overlay_cues 的 t 已經是成品時間，直接用
    stickers = [
        StickerItem(
            id=f"stk{i}",
            kind="sticker",
            start=c.t,
            end=min(c.t + c.duration, total),
            asset_id=c.asset,
            x=50.0,
            y=40.0,
            scale=100.0,
        )
        for i, c in enumerate(plan.overlay_cues)
        if c.kind == "sticker"
    ]
    vfx = [
        VfxItem(
            id=f"vfx{i}",
            kind="vfx",
            start=c.t,
            end=min(c.t + c.duration, total),
            effect_id=c.asset,
            intensity=100.0,
        )
        for i, c in enumerate(plan.overlay_cues)
        if c.kind == "effect"
    ]

    # ── filter track：style 決定一個涵蓋全片的濾鏡
    filter_id = STYLE_TO_FILTER[plan.style]
    filters = (
        [FilterItem(id="flt0", kind="filter", start=0.0, end=total, filter_id=filter_id)]
        if filter_id
        else []
    )

    # tracks[0] 是螢幕最上層 → 文字在最上面
    return Clip(
        id=clip_id,
        session_id=session_id,
        title=plan.title,
        cover_at=min(1.0, total / 2),
        segments=segments,
        tracks=[
            Track(id="tr-text", kind="text", items=[title, *subtitles]),
            Track(id="tr-sticker", kind="sticker", items=stickers),
            Track(id="tr-vfx", kind="vfx", items=vfx),
            Track(id="tr-filter", kind="filter", items=filters),
        ],
    )
