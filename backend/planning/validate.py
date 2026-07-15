"""精剪的純邏輯層：切點對齊語句、LLM 回傳的驗證/夾界。

搬自 Anri 的 backend/core/clip_planning.py。這是「LLM 不能直接控制 ffmpeg」原則的
具體實作：LLM 只給建議，切點對齊語句邊界、尾勁、唱歌硬夾界、素材白名單全由這裡把關。

常數（CONTEXT_PAD / TAIL_PAD / MIN_SEG_LEN …）是實跑調出來的，不要憑感覺改。

與 Anri 原版唯一的差異：**移除 bgm 的解析與傳遞**（本版不做 BGM，設計 §13）。
prompt 與 LLM 往返在 backend/llm/agents/director.py；本模組只留無副作用的函式與常數。
"""

from __future__ import annotations

from backend.asr.models import AnnotatedTranscript
from backend.planning.models import ClipPlan, ClipSegment, FancyCue, OverlayCue
from backend.signals.models import CandidateWindow

CONTEXT_PAD = 60.0  # 給 LLM 看候選視窗前後各 60 秒的上下文
REVISE_PAD = 120.0  # 重剪時給更寬的上下文，讓它有空間補足前因後果
MIN_LEN, MAX_LEN = 15.0, 120.0  # 下限 15：資訊密度高的短段落（懶人包型）也可成片
SNAP_TOLERANCE = 8.0  # 對齊語句外擴後允許略超 MAX_LEN 的餘裕
TAIL_PAD = 0.6  # 結尾尾勁：whisper 句尾時間戳常偏早，多帶一點避免話音剛落硬斷
MIN_SEG_LEN = 8.0
MAX_SEGMENTS = 4


def singing_bounds(source_window: CandidateWindow) -> tuple[float, float] | None:
    """從候選視窗的 singing evidence 還原「實際唱歌區間」（唱歌本身的起訖，不是合併後的視窗起訖）。

    merge_windows 可能把唱歌視窗跟後續的聊天反應視窗聯集成一個更大的視窗（例如唱完歌回頭
    看留言引發的一波 chat_velocity），此時 source_window.start/end 已經不等於實際唱歌的起訖。
    每個 SignalEvidence 物件在合併時是原樣保留、只是被串進同一個 list，所以 window_start/
    window_end 這兩個「未經聯集」的欄位仍然可靠。多筆 singing evidence 取其最外層聯集，
    因為片段仍應涵蓋所有被判定為唱歌的子區間。
    """
    starts = [
        e.window_start
        for e in source_window.evidence
        if e.signal == "singing" and e.window_start is not None
    ]
    ends = [
        e.window_end
        for e in source_window.evidence
        if e.signal == "singing" and e.window_end is not None
    ]
    if not starts or not ends:
        return None
    return min(starts), max(ends)


def snap_to_sentences(
    transcript: AnnotatedTranscript, start: float, end: float
) -> tuple[float, float]:
    """把切點外擴對齊逐字稿語句邊界：start 落在句中→退到句首；end 落在句中→補到句尾。"""
    for s in transcript.segments:
        if s.end > start:
            if s.start < start:
                start = s.start
            break
    for s in reversed(transcript.segments):
        if s.start < end:
            if s.end > end:
                end = s.end
            break
    return round(start, 1), round(end, 1)


def parse_style_plan(
    result: dict,
    transcript: AnnotatedTranscript,
    duration_sec: float,
    clip_id: str,
    source_window: CandidateWindow,
    asset_ids: set[str],
) -> ClipPlan | None:
    """LLM 導演腳本 → 驗證/夾界/對齊語句/過濾非法素材 → ClipPlan；不合格回 None。"""
    if not result.get("usable"):
        return None
    segs: list[ClipSegment] = []
    for item in (result.get("segments") or [])[:MAX_SEGMENTS]:
        try:
            start, end = float(item["start"]), float(item["end"])
        except (KeyError, ValueError, TypeError):
            continue
        start = max(0.0, start)
        end = min(duration_sec, end)
        start, end = snap_to_sentences(transcript, start, end)
        end = round(min(duration_sec, end + TAIL_PAD), 1)
        if end - start >= MIN_SEG_LEN:
            segs.append(ClipSegment(start=start, end=end))
    segs.sort(key=lambda s: s.start)
    merged: list[ClipSegment] = []
    for s in segs:  # 重疊或近鄰（<1s 間隔）片段合併
        if merged and s.start <= merged[-1].end + 1.0:
            merged[-1] = ClipSegment(start=merged[-1].start, end=max(merged[-1].end, s.end))
        else:
            merged.append(s)

    sing = singing_bounds(source_window)
    if sing is not None:
        # 程式層保險：LLM 可能沒聽話，把唱完歌回頭講話／看聊天室的內容剪進去
        # （snap_to_sentences 對齊語句邊界在前面已跑完，這裡直接硬夾在唱歌區間內，
        # 不會再被句子邊界往外推）。夾完短於 MIN_SEG_LEN 的段落直接丟棄。
        sing_start, sing_end = sing
        clamped: list[ClipSegment] = []
        for s in merged:
            cs, ce = max(s.start, sing_start), min(s.end, sing_end)
            if ce - cs >= MIN_SEG_LEN:
                clamped.append(ClipSegment(start=round(cs, 1), end=round(ce, 1)))
        merged = clamped

    total = sum(s.end - s.start for s in merged)
    if not merged or not (MIN_LEN <= total <= MAX_LEN + SNAP_TOLERANCE):
        return None

    style = (
        result.get("style")
        if result.get("style") in ("funny", "touching", "music", "theme", "hype")
        else "theme"
    )
    words = [str(w).strip() for w in (result.get("highlight_words") or []) if str(w).strip()][:8]
    cues: list[OverlayCue] = []
    for c in (result.get("overlay_cues") or [])[:6]:
        try:
            cue = OverlayCue(
                t=float(c["t"]),
                kind=c["kind"],
                asset=str(c["asset"]),
                duration=float(c.get("duration", 2.0)),
            )
        except Exception:
            continue
        if cue.asset in asset_ids and 0 <= cue.t < total:
            cues.append(cue)

    _FANCY_FAMILIES = {
        "baofxiao", "baochong", "biaoti", "chaofeng", "ganga",
        "jingxia", "jinju", "ktv", "retie", "xuannian",
    }
    fancies: list[FancyCue] = []
    for c in (result.get("fancy_cues") or [])[:6]:
        try:
            text = str(c["text"]).strip()
            fam = str(c["family"]).strip()
            t = float(c["t"])
        except (KeyError, ValueError, TypeError):
            continue
        if text and fam in _FANCY_FAMILIES and 0 <= t < total:
            fancies.append(FancyCue(t=round(t, 1), text=text[:12], family=fam))
    return ClipPlan(
        clip_id=clip_id,
        segments=merged,
        clip_type=(
            result.get("clip_type")
            if result.get("clip_type") in ("retention", "acquisition")
            else "retention"
        ),
        style=style,
        title=str(result.get("title", "")),
        hashtags=[str(h) for h in result.get("hashtags", [])],
        reason=str(result.get("reason", "")),
        highlight_words=words,
        overlay_cues=cues,
        fancy_cues=fancies,
        source_window=source_window,
    )
