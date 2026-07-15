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
from functools import lru_cache

from backend.asr.models import AnnotatedTranscript
from backend.catalog.templates import load_templates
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


FANCY_Y_BASE = 40.0  # 漂浮花字的基準高度（畫面中段），逐個往下飄移
FANCY_FONT_SIZE = 60
FANCY_DURATION = 1.8


def _signal_label(plan: ClipPlan) -> str:
    """把訊號證據濃縮成前端時間軸上顯示的短標籤。"""
    signals = {e.signal for e in plan.source_window.evidence}
    if "angle" in signals:
        detail = next(e.detail for e in plan.source_window.evidence if e.signal == "angle")
        return detail[:6] or "切角"
    if "singing" in signals:
        return "唱歌"
    if "content_llm" in signals:
        return "內容"
    if "keyword_density" in signals:
        return "爆笑"
    if "chat_velocity" in signals:
        return "聊天爆量"
    return "候選"


@lru_cache
def _family_template(family: str) -> str | None:
    """該家族的代表模板 id（家族第一支）。目錄載入失敗或家族不存在 → None。"""
    try:
        for tpl in load_templates():
            if tpl.family == family:
                return tpl.id
    except Exception:
        return None
    return None


def _fancy_items(cues, total: float) -> list[TextItem]:
    """FancyCue → 漂浮花字 TextItem。位置 deterministic 飄移；
    家族查無或落片尾致零長度 → 跳過（降級不擋出片）。"""
    items: list[TextItem] = []
    for i, c in enumerate(cues):
        tid = _family_template(c.family)
        if tid is None:
            continue
        start = round(c.t, 2)
        end = round(min(c.t + FANCY_DURATION, total), 2)
        if end <= start:
            continue
        items.append(
            TextItem(
                id=f"fan{i}",
                kind="text",
                start=start,
                end=end,
                text=c.text,
                x=15.0 + (i * 29) % 65,
                y=FANCY_Y_BASE + (i * 19) % 30,
                style=TextStyle(template_id=tid, font_size=FANCY_FONT_SIZE, scale=110.0),
                spans=[],
            )
        )
    return items


def plan_to_clip(
    plan: ClipPlan,
    transcript: AnnotatedTranscript,
    clip_id: str,
    session_id: str,
    *,
    silences: Sequence[tuple[float, float]] = (),
    events: Sequence[AudienceEvent] = (),
    duration_sec: float = 0.0,
) -> Clip:
    evidence_detail = (
        plan.source_window.evidence[0].detail if plan.source_window.evidence else ""
    )
    label = _signal_label(plan)

    # 去留白：挖掉真實靜音（silencedetect 給的），把粗略區間切成緊湊有聲片段。
    # silences 為空（測試、或 ffmpeg 失敗）時，每段原封不動 → 與過去行為一致。
    groups = tighten_ranges(plan.segments, silences, events, duration_sec)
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

    # tracks[0] 是螢幕最上層 → 文字三軌（字幕/標題/花字）在最上面。
    # 三條獨立文字軌避免同軌重疊：頂部大標、底部字幕、漂浮花字各自一 lane（剪映式堆疊）。
    return Clip(
        id=clip_id,
        session_id=session_id,
        title=plan.title,
        tags=plan.hashtags,
        reason=plan.reason,
        cover_at=min(1.0, total / 2),
        segments=segments,
        tracks=[
            Track(id="tr-caption", kind="text", items=subtitles),
            Track(id="tr-headline", kind="text", items=[title]),
            Track(id="tr-fancy", kind="text", items=_fancy_items(plan.fancy_cues, total)),
            Track(id="tr-sticker", kind="sticker", items=stickers),
            Track(id="tr-vfx", kind="vfx", items=vfx),
            Track(id="tr-filter", kind="filter", items=filters),
        ],
    )
