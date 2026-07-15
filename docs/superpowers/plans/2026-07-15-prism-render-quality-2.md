# 成品品質優化（第二輪）實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 提升逐字稿準度（ASR）、修花字標題爆版（標題長度上限）、砍掉對話留白（chat-aware 去留白）。

**Architecture:** 三個獨立修法。ASR 只改模型參數；標題在 Director prompt + to_clip 兩層設限；去留白新增純函式模組 `tighten.py`，用逐字稿句子空檔 + 聊天熱度決定切點，接在 `plan_to_clip` 建 VideoSegment 之前。

**Tech Stack:** Python + pytest；faster-whisper；既有 `chat_reaction_strength` 訊號。

**設計文件：** `docs/superpowers/specs/2026-07-15-prism-render-quality-2-design.md`
**分支：** `feat/render-quality-2`（off `chore/drop-emoji-stickers`）。

## Global Constraints

- **三個修法互相獨立**，各自可測、各自 commit。
- **去留白 deterministic**（不靠 LLM）；無 log → 純去靜音降級；區間無逐字稿 → 原樣保留。
- **去留白切點用硬切**（`transition_out=None`）；只有原 Director 段落之間的場景邊界保留「淡入淡出」，全片最後一段不 fade。
- **不動前端**；不做繁簡轉換/詞典校正。
- 常數：`SILENCE_GAP=0.8`、`PAD=0.15`、`CHAT_KEEP=0.5`；`TITLE_MAX_CHARS=14`。

---

### Task 1: ASR 換 medium + beam search

**Files:**
- Modify: `backend/asr/whisper.py`
- Test: `tests/test_asr_whisper.py`

**Interfaces:**
- Produces: `FasterWhisperASR(model_size="medium", beam_size=5)`；`transcribe` 用 `self.beam_size`

- [ ] **Step 1: 寫測試（預設值）**

`tests/test_asr_whisper.py` —— 先看檔案是否存在（`split_by_punctuation` 的測試在這）。追加：

```python
def test_defaults_are_medium_and_beam5():
    from backend.asr.whisper import FasterWhisperASR

    asr = FasterWhisperASR()
    assert asr.model_size == "medium"
    assert asr.beam_size == 5
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_asr_whisper.py -k defaults -q`
Expected: FAIL（目前預設 small、且沒有 beam_size 屬性）

- [ ] **Step 3: 改預設 + beam_size 參數化**

`backend/asr/whisper.py`：把 `FasterWhisperASR.__init__` 與 `transcribe` 改成：

```python
class FasterWhisperASR:
    """本機 CPU 轉錄。medium / int8 / beam=5 —— 準度優先（demo 品質）。"""

    def __init__(self, model_size: str = "medium", beam_size: int = 5) -> None:
        self.model_size = model_size
        self.beam_size = beam_size

    def transcribe(
        self, video: Path, on_progress: Callable[[float, float], None] | None = None
    ) -> AnnotatedTranscript:
        from faster_whisper import WhisperModel

        model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
        segments, info = model.transcribe(
            str(video),
            language="zh",
            beam_size=self.beam_size,
            vad_filter=True,
            word_timestamps=True,
            initial_prompt="以下是台灣直播主的繁體中文直播內容。",
        )
```

（其餘 for-loop 收詞、`split_by_punctuation` 不變。）

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_asr_whisper.py -q`
Expected: 全過（新測試 + 既有斷句測試）

- [ ] **Step 5: Commit**

```bash
git add backend/asr/whisper.py tests/test_asr_whisper.py
git commit -m "feat(asr): default to medium model + beam_size=5 for accuracy

逐字稿準度優先；beam_size 參數化。有快取，首轉較久只付一次。"
```

---

### Task 2: 標題長度上限（花字不爆版）

**Files:**
- Modify: `backend/llm/agents/director.py`（prompt 兩處）、`backend/planning/to_clip.py`（硬截斷）
- Test: `tests/test_to_clip.py`

**Interfaces:**
- Produces: `to_clip` 產出的標題 TextItem `text` 長度 ≤ `TITLE_MAX_CHARS`（超過去尾加「…」）

- [ ] **Step 1: 寫截斷測試**

`tests/test_to_clip.py` 追加：

```python
def test_long_title_is_truncated_for_the_overlay():
    from backend.planning.to_clip import TITLE_MAX_CHARS

    plan = PLAN.model_copy(update={"title": "這是一個非常非常長會爆版的花字標題超過上限一大截"})
    clip = plan_to_clip(plan, TRANSCRIPT, clip_id="c", session_id="s")
    title_item = clip.tracks[0].items[0]  # 標題是 text 軌第一個
    assert len(title_item.text) <= TITLE_MAX_CHARS
    assert title_item.text.endswith("…")
    assert clip.title == plan.title  # clip.title（UI/檔名）保留完整
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_to_clip.py -k truncated -q`
Expected: FAIL（`TITLE_MAX_CHARS` 不存在 / 標題沒截斷）

- [ ] **Step 3: 實作截斷 + 改 prompt**

`backend/planning/to_clip.py`：`TITLE_FONT_SIZE = 72` 之後加常數與 helper：

```python
TITLE_MAX_CHARS = 14  # 花字模板文字框放得下的上限


def _fit_title(text: str) -> str:
    """花字模板不換行、字級固定，長標題會爆版 → 截到上限、超過去尾加「…」。"""
    return text if len(text) <= TITLE_MAX_CHARS else text[: TITLE_MAX_CHARS - 1] + "…"
```

把 `title = TextItem(...)` 裡的 `text=plan.title` 改成 `text=_fit_title(plan.title)`。`Clip(..., title=plan.title, ...)`（clip.title）保留完整不變。

`backend/llm/agents/director.py`：把兩處 title 指示改短：
- 主 SYSTEM 的「7. title 要有吸引力（繁體中文，短影音風格），hashtags 3–5 個。」→
  「7. title 要短、punchy、像標題卡不像句子（繁體中文，**≤14 字**），hashtags 3–5 個。」
- REGEN 規則的「- title：繁體中文短影音標題，要有吸引力，不超過 30 字。」→
  「- title：繁體中文短影音標題卡，要 punchy、**不超過 14 字**。」

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_to_clip.py -q`
Expected: 全過（新截斷測試 + 既有 to_clip 測試）

- [ ] **Step 5: Commit**

```bash
git add backend/planning/to_clip.py backend/llm/agents/director.py tests/test_to_clip.py
git commit -m "fix(render): cap title length so fancy templates don't overflow

Director 要求 ≤14 字短標題；to_clip 硬截斷花字 overlay 文字（clip.title 保留完整）。"
```

---

### Task 3: 去留白核心 `tighten.py`

**Files:**
- Create: `backend/planning/tighten.py`
- Test: `tests/test_tighten.py`

**Interfaces:**
- Consumes: `AnnotatedTranscript`（`.segments[].start/.end`）、`ClipSegment`（`.start/.end`）、`AudienceEvent`、`chat_reaction_strength`（`backend/signals/reaction.py`）
- Produces: `tighten_ranges(segments, transcript, events, duration_sec) -> list[list[tuple[float, float]]]`（依輸入段落分組；每組是該段去留白後的多個 [start, end] 塊）
- Produces: 常數 `SILENCE_GAP=0.8`、`PAD=0.15`、`CHAT_KEEP=0.5`

- [ ] **Step 1: 寫測試**

`tests/test_tighten.py`（新檔）：

```python
from backend.asr.models import AnnotatedTranscript, TranscriptSegment
from backend.ingest.events import AudienceEvent, AudienceEventKind
from backend.planning.models import ClipSegment
from backend.planning.tighten import tighten_ranges


def _seg(a, b):
    return TranscriptSegment(start=a, end=b, speaker="主播", text="x")


def _chat(ms):
    return AudienceEvent(event_id=f"c{ms}", at_ms=ms, kind=AudienceEventKind.CHAT)


def test_contiguous_transcript_is_noop():
    # 兩句相接、無大空檔 → 不切，維持整段
    tr = AnnotatedTranscript(segments=[_seg(10.0, 14.0), _seg(14.0, 18.0)])
    groups = tighten_ranges([ClipSegment(start=10.0, end=18.0)], tr, [], 100.0)
    assert groups == [[(10.0, 18.0)]]


def test_quiet_gap_is_cut():
    # 兩句之間 3 秒空檔、聊天室也冷 → 切成兩塊、丟掉中間留白
    tr = AnnotatedTranscript(segments=[_seg(10.0, 13.0), _seg(16.0, 18.0)])
    groups = tighten_ranges([ClipSegment(start=10.0, end=18.0)], tr, [], 100.0)
    assert len(groups[0]) == 2  # 切開
    (a0, b0), (a1, b1) = groups[0]
    assert b0 < a1  # 中間那段留白被丟掉


def test_active_chat_gap_is_kept():
    # 同樣 3 秒空檔，但空檔內聊天爆量 → 保留（主播在互動）
    tr = AnnotatedTranscript(segments=[_seg(10.0, 13.0), _seg(16.0, 18.0)])
    events = [_chat(ms) for ms in range(13000, 16000, 100)]  # 空檔內 30 則
    groups = tighten_ranges([ClipSegment(start=10.0, end=18.0)], tr, events, 100.0)
    assert len(groups[0]) == 1  # 沒切，留白保留


def test_range_without_transcript_is_kept_as_is():
    tr = AnnotatedTranscript(segments=[_seg(0.0, 2.0)])  # 不涵蓋 [10,18]
    groups = tighten_ranges([ClipSegment(start=10.0, end=18.0)], tr, [], 100.0)
    assert groups == [[(10.0, 18.0)]]


def test_pieces_stay_within_segment_bounds():
    tr = AnnotatedTranscript(segments=[_seg(9.0, 13.0), _seg(16.0, 19.0)])  # 超出 [10,18]
    groups = tighten_ranges([ClipSegment(start=10.0, end=18.0)], tr, [], 100.0)
    for a, b in groups[0]:
        assert 10.0 <= a < b <= 18.0  # padding 夾在段落內
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_tighten.py -q`
Expected: FAIL（模組不存在）

- [ ] **Step 3: 實作 tighten.py**

`backend/planning/tighten.py`（新檔）：

```python
"""去留白：把 Director 選的粗略區間，依逐字稿句子空檔切成多段緊湊有聲片段。

逐字稿用 vad_filter 轉錄，句子之間的空檔＝無聲段。但聊天室在動的沉默（主播看/回
聊天室）是有內容的沉默 → 用 chat_reaction_strength 判斷是否保留。deterministic。
"""
from __future__ import annotations

from collections.abc import Sequence

from backend.asr.models import AnnotatedTranscript
from backend.ingest.events import AudienceEvent
from backend.planning.models import ClipSegment
from backend.signals.reaction import chat_reaction_strength

SILENCE_GAP = 0.8   # 句子空檔 > 這個秒數才算「留白候選」
PAD = 0.15          # 每句前後留白，避免切到字頭字尾
CHAT_KEEP = 0.5     # 空檔內聊天熱度 ≥ 這個值 → 保留（有內容的沉默）


def tighten_ranges(
    segments: Sequence[ClipSegment],
    transcript: AnnotatedTranscript,
    events: Sequence[AudienceEvent],
    duration_sec: float,
) -> list[list[tuple[float, float]]]:
    """回傳依輸入段落分組的去留白區間。每組 = 該段落去留白後的多個 [start, end]。"""
    groups: list[list[tuple[float, float]]] = []
    for seg in segments:
        s, e = seg.start, seg.end
        spoken = [
            (max(s, t.start), min(e, t.end))
            for t in transcript.segments
            if t.end > s and t.start < e
        ]
        spoken = [(a, b) for a, b in spoken if b > a]
        if not spoken:
            groups.append([(s, e)])  # 沒逐字稿可依據 → 原樣保留
            continue
        spoken.sort()
        padded = [(max(s, a - PAD), min(e, b + PAD)) for a, b in spoken]

        merged: list[list[float]] = [list(padded[0])]
        for a, b in padded[1:]:
            gap = a - merged[-1][1]
            keep = gap <= SILENCE_GAP or (
                chat_reaction_strength(events, duration_sec, merged[-1][1], a) >= CHAT_KEEP
            )
            if keep:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        groups.append([(a, b) for a, b in merged])
    return groups
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_tighten.py -q`
Expected: 全過

- [ ] **Step 5: Commit**

```bash
git add backend/planning/tighten.py tests/test_tighten.py
git commit -m "feat(planning): chat-aware de-silence (tighten_ranges)

逐字稿句子空檔 > 門檻即留白候選；聊天熱度 ≥ 門檻則保留（主播互動），否則切掉。
deterministic、可調（SILENCE_GAP/PAD/CHAT_KEEP）。"
```

---

### Task 4: 接進 to_clip + pipeline

**Files:**
- Modify: `backend/planning/to_clip.py`（`plan_to_clip` 接 `events`/`duration_sec`、用 `tighten_ranges` 建段、硬切/場景 fade）
- Modify: `backend/pipeline.py`（`analyse` 把 `events`/`duration_sec` 傳進 `plan_to_clip`）
- Test: `tests/test_to_clip.py`、`tests/test_pipeline_e2e.py`

**Interfaces:**
- Consumes: Task 3 `tighten_ranges`
- Produces: `plan_to_clip(plan, transcript, clip_id, session_id, *, events=(), duration_sec=0.0)`；去留白後多段、段內硬切、原段落邊界 fade

- [ ] **Step 1: 寫去留白後段數測試**

`tests/test_to_clip.py` 追加（用有大空檔的逐字稿 → 應切成兩段、段內硬切）：

```python
def test_de_silence_splits_on_quiet_gap():
    tr = AnnotatedTranscript(segments=[
        TranscriptSegment(start=10.0, end=13.0, speaker="主播", text="前半"),
        TranscriptSegment(start=16.0, end=18.0, speaker="主播", text="後半"),
    ])
    plan = PLAN.model_copy(update={"segments": [ClipSegment(start=10.0, end=18.0)]})
    clip = plan_to_clip(plan, tr, clip_id="c", session_id="s", events=[], duration_sec=100.0)
    assert len(clip.segments) == 2  # 中間 3 秒乾等被切掉
    assert clip.segments[0].transition_out is None  # 去留白用硬切
    assert clip.program_duration() < 8.0  # 成品比原區間短（留白沒了）
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_to_clip.py -k de_silence -q`
Expected: FAIL（`plan_to_clip` 還沒有 events/duration_sec、也沒去留白）

- [ ] **Step 3: 改 plan_to_clip**

`backend/planning/to_clip.py`：

檔頭 import 加這三行（`to_clip.py` 目前沒有 `Sequence`）：

```python
from collections.abc import Sequence

from backend.ingest.events import AudienceEvent
from backend.planning.tighten import tighten_ranges
```

`plan_to_clip` 簽名加參數（keyword-only、有預設 → 既有呼叫不變）：

```python
def plan_to_clip(
    plan: ClipPlan,
    transcript: AnnotatedTranscript,
    clip_id: str,
    session_id: str,
    *,
    events: Sequence[AudienceEvent] = (),
    duration_sec: float = 0.0,
) -> Clip:
```

把現有建 `segments` 的 list comprehension 換成去留白版：

```python
    groups = tighten_ranges(plan.segments, transcript, events, duration_sec)
    segments = []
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
```

（`AnnotatedTranscript` 已在檔頭 import；`label`/`evidence_detail` 在上方已算好，順序不變。）

- [ ] **Step 4: analyse 傳 events + duration_sec**

`backend/pipeline.py`：把 `plan_to_clip(...)` 呼叫改成：

```python
            plan_to_clip(
                plan, transcript, clip_id=f"{session_id}-clip{i}", session_id=session_id,
                events=events, duration_sec=duration_sec,
            )
```

（`events` 與 `duration_sec` 在 `analyse` 內都已存在。）

- [ ] **Step 5: 跑 to_clip + pipeline 測試**

Run: `uv run pytest tests/test_to_clip.py tests/test_pipeline_e2e.py -q`
Expected: 全過（新去留白測試 + 既有測試——既有 to_clip fixture 的逐字稿連續、去留白為 no-op，段數/時長不變）

- [ ] **Step 6: 全套測試**

Run: `uv run pytest -q`
Expected: 全過（gateway/hyperframes 仍 deselect）

- [ ] **Step 7: Commit**

```bash
git add backend/planning/to_clip.py backend/pipeline.py tests/test_to_clip.py
git commit -m "feat(pipeline): apply chat-aware de-silence when building clips

plan_to_clip 用 tighten_ranges 把粗略區間切成緊湊有聲片段（段內硬切、場景邊界 fade）；
analyse 傳入 events/duration_sec。連續逐字稿為 no-op，既有行為不變。"
```

---

## 完成後的狀態

- 逐字稿用 medium+beam5、準度提升（首轉較久、有快取）。
- 花字標題 ≤14 字、不再爆版；`clip.title` 保留完整。
- clip 內部乾等被砍掉（聊天在動的沉默保留）；成品更緊湊。

## 已知風險與限制

- **ASR 首轉慢**（CPU medium+beam5）——有快取只付一次；舊快取要手動刪才會用新模型重轉。
- **去留白門檻**：太低會切掉正常呼吸 → `SILENCE_GAP=0.8`+`PAD=0.15` 保守起步，看成品調。
- **標題 14 字**可能截語意 → Director prompt 先要求短標題，硬截斷只是保險。
- **chat 對齊**：`chat_reaction_strength` 依 log 對齊後的 `at_ms`；對齊不準只影響「保留 vs 切」的邊界個案，不會壞片。
