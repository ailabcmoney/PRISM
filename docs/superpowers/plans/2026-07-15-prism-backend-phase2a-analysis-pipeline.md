# PRISM 後端重做 Phase 2a：分析管線（能力層）— 實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 從一支真實直播影片 + Kibana log，跑完整分析管線，產出一份**真的多軌 `Clip` JSON** —— 含 AI 選好的片段、逐句可編輯的字幕（含重點字）、花字標題、貼圖、特效與濾鏡。CLI 可跑，尚不含 HTTP API 與 job queue（那是 Phase 2b）。

**Architecture:** `影片 + log → ASR → 訊號 → LLM agents → ClipPlan → 多軌 Clip`。LLM 只吐 Anri 那份調過多輪的格式（`segments` / `style` / `title` / `highlight_words` / `overlay_cues`），**prompt 一行都不改**；轉成多軌 `Clip` 的工作全部由 deterministic code 做 —— 這是「LLM 不直接控制 ffmpeg」原則的具體實作。

**Tech Stack:** faster-whisper（本機 CPU ASR）、LiteLLM gateway（OpenAI 相容，`gpt-5.4`）、Pydantic

**設計文件：** `docs/superpowers/specs/2026-07-15-prism-backend-rebuild-design.md`
**前置：** Phase 1（`docs/superpowers/plans/2026-07-15-prism-backend-phase1-contract-and-catalogs.md`）已完成 —— domain、catalog、chat_log parser 都在。

## Global Constraints

- **Python 3.12**。`faster-whisper 1.2.1` + `ctranslate2 4.8.1` 已實測可裝。
- **LLM 走 LiteLLM gateway，不需要 port-forward**。設定已在 `.env`：
  ```
  OPENAI_BASE_URL=https://xlab-test.cmoney.tw/litellm/v1
  OPENAI_MODEL=gpt-5.4
  ```
  Key 有效期到 2026-08-13。
- **不做 BGM**（設計 §13）。Anri 的 Director prompt 有 `bgm` 欄位與規則 6 —— **要從 prompt 中移除**，不是產出後忽略：讓 LLM 為一個不會被使用的欄位做決策，只是浪費 token 並增加它出錯的機會。
- **反應型訊號只有 `chat_velocity` 一路可靠**（設計 §6.2.2）：gift 完全沒資料、笑聲關鍵字幾乎沒訊號。內容型（Analyst）與唱歌（SongScout）是主力。
- **ASR 很慢**（74 分鐘影片約 30–60 分鐘 CPU 轉錄）。**開發一律用 Task 1 切出來的短片段**，完整長度只在最後驗證時跑一次。
- 時間單位一律秒（float）。Anri 的模組原生就是秒，與我們的 domain 一致。

## File Structure

```
backend/
  asr/
    __init__.py
    models.py           TranscriptSegment / AnnotatedTranscript
    whisper.py          faster-whisper + 標點優先中文斷句（搬自 Anri）
  signals/
    __init__.py
    models.py           SignalEvidence / CandidateWindow / SingingAnalysis
    reaction.py         chat_velocity / keyword_density（改吃我們的 AudienceEvent）
    merge.py            merge_windows（多訊號共振加成）
  llm/
    __init__.py
    client.py           LiteLLM gateway adapter（OpenAI 相容）
    agents/
      __init__.py
      base.py           Agent（單次重試）
      analyst.py        內容型選段
      song_scout.py     唱歌偵測
      director.py       精剪導演（移除 BGM）
      reviewer.py       審片閘門
  planning/
    __init__.py
    models.py           ClipPlan / ClipSegment / OverlayCue
    validate.py         parse_style_plan（LLM 輸出的規則驗證，搬自 Anri）
    to_clip.py          ★ ClipPlan → 多軌 Clip（本 Phase 的核心新工作）
    subtitles.py        逐字稿 → 逐句 TextItem（含 highlight_words → spans）
  pipeline.py           串起來的 orchestrator
scripts/
  make_test_clip.py     從真實影片切測試片段
  analyse.py            CLI：影片 + log → Clip JSON
tests/
  test_asr.py
  test_signals.py
  test_llm_client.py
  test_planning_validate.py
  test_to_clip.py       ★ 核心
  test_subtitles.py
  test_pipeline_e2e.py
  fixtures/
    transcript_sample.json
```

---

### Task 1: 測試素材（切短片段）

74 分鐘影片跑 ASR 要 30–60 分鐘，開發迭代會崩潰。切一段**含已知 chat 峰值**的短片段。

Phase 1 實測 `3654414` 的 chat 峰值集中在 4:00–5:00（10 則/10秒，基線的 10 倍）。切 **3:00–11:00**（8 分鐘，涵蓋該峰值群）。

**Files:**
- Create: `scripts/make_test_clip.py`
- Create（產出，不進 git）: `.local/testdata/clip8min.mp4`、`.local/testdata/clip8min_log.csv`

**Interfaces:**
- Produces: 8 分鐘影片 + 對應時間平移過的 log

- [ ] **Step 1: 寫腳本**

```python
# scripts/make_test_clip.py
"""從真實直播切一段測試素材（影片 + 對應的 log）。

74 分鐘影片跑 ASR 要 30-60 分鐘，開發時用不起。切一段含已知 chat 峰值的短片段。

log 的時間必須跟著平移：原 log 的 at_ms 是相對「原片 0ms」，切出來的片段
其 0ms 對應原片的 --start 秒，所以 at_ms 要減掉 start*1000，落在片段外的丟掉。

用法：
    uv run python scripts/make_test_clip.py --start 180 --duration 480
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA = Path.home() / "langlive-hackathon-data"
OUT_DIR = REPO_ROOT / ".local" / "testdata"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video-id", default="3654414")
    ap.add_argument("--start", type=float, default=180.0, help="原片起點（秒）")
    ap.add_argument("--duration", type=float, default=480.0, help="長度（秒）")
    args = ap.parse_args()

    src_video = DATA / f"{args.video_id}_video.mp4"
    src_log = DATA / f"{args.video_id}_log.csv"
    if not src_video.exists():
        raise SystemExit(f"❌ 找不到 {src_video}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_video = OUT_DIR / "clip8min.mp4"
    out_log = OUT_DIR / "clip8min_log.csv"

    # 影片：重新編碼（不用 -c copy，避免關鍵幀對不上導致開頭黑畫面）
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-ss", str(args.start), "-i", str(src_video),
         "-t", str(args.duration), "-c:v", "libx264", "-preset", "veryfast",
         "-c:a", "aac", str(out_video)],
        check=True,
    )
    print(f"✅ 影片：{out_video}")

    # log：時間平移。onRoomCreated / owner_leave 必須保留（parser 用它們對齊），
    # 但 owner_leave 要重寫成「片段結束時刻」，否則對齊會算錯。
    rows = list(csv.DictReader(src_log.read_text(encoding="utf-8").splitlines()))
    kept: list[dict] = []
    for row in rows:
        try:
            payload = json.loads(row["message"])
        except (json.JSONDecodeError, KeyError):
            continue
        if payload.get("msg") in ("onRoomCreated", "owner_leave"):
            kept.append(row)  # 對齊用的錨點，原樣保留
        elif payload.get("msg") == "msg":
            kept.append(row)

    with out_log.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["@timestamp", "message", "msg"])
        w.writeheader()
        w.writerows(kept)
    print(f"✅ log：{out_log}（{len(kept)} 列）")
    print("\n注意：log 仍是原片的絕對時間。ingest 時要傳「原片」的 duration 才對得齊，")
    print("      或直接用 --start/--duration 的偏移在 pipeline 裡處理。")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 執行並驗證**

```bash
uv run python scripts/make_test_clip.py --start 180 --duration 480
ffprobe -v error -show_entries format=duration -of csv=p=0 .local/testdata/clip8min.mp4
```

Expected: `480.0` 左右

- [ ] **Step 3: 確認 .local/ 已被 gitignore**

Run: `git check-ignore -v .local/testdata/clip8min.mp4`
Expected: 有輸出（Phase 1 已把 `.local/` 加進 .gitignore）

- [ ] **Step 4: Commit**

```bash
git add scripts/make_test_clip.py
git commit -m "feat(scripts): cut a short test clip from the real stream

74 分鐘影片跑 ASR 要 30-60 分鐘，開發用不起。切 3:00-11:00 這 8 分鐘
（含 Phase 1 實測到的 chat 峰值群）。"
```

---

### Task 2: ASR（faster-whisper + 標點優先中文斷句）

搬 Anri 的 `whisper_asr.py`。他的斷句演算法是實跑調出來的資產（標點優先、22 字兜底、0.6s 停頓），照抄。

**Files:**
- Modify: `pyproject.toml`（加 `faster-whisper`）
- Create: `backend/asr/__init__.py`、`backend/asr/models.py`、`backend/asr/whisper.py`
- Create: `tests/test_asr.py`

**Interfaces:**
- Produces:
  - `TranscriptSegment`：`start: float`、`end: float`、`speaker: str`、`text: str`
  - `AnnotatedTranscript`：`segments: list[TranscriptSegment]`，method `excerpt(start, end) -> str`
  - `ASRProvider` protocol：`transcribe(video: Path, on_progress=None) -> AnnotatedTranscript`
  - `FasterWhisperASR(model_size="small")`
  - `split_by_punctuation(words) -> list[TranscriptSegment]`（純函式，可單測）

- [ ] **Step 1: 加依賴**

```bash
uv add faster-whisper
```

- [ ] **Step 2: 寫 models.py**

```python
# backend/asr/models.py
"""逐字稿的資料型別。

時間是秒（float），與 domain 一致。speaker 目前恆為「主播」——
diarization 是 Anri 的 stub，本版不做多人分離。
"""
from __future__ import annotations

from pydantic import BaseModel


class TranscriptSegment(BaseModel):
    start: float
    end: float
    speaker: str
    text: str


class AnnotatedTranscript(BaseModel):
    segments: list[TranscriptSegment]

    def excerpt(self, start: float, end: float) -> str:
        """取 [start, end] 區間的帶時間戳逐字稿，供 LLM prompt 使用。"""
        return "\n".join(
            f"[{s.start:.1f}-{s.end:.1f}] {s.speaker}: {s.text}"
            for s in self.segments
            if s.end >= start and s.start <= end
        )
```

- [ ] **Step 3: 寫失敗的測試（斷句是純函式，先測它）**

```python
# tests/test_asr.py
from backend.asr.whisper import Word, split_by_punctuation


def _w(text: str, start: float, end: float) -> Word:
    return Word(word=text, start=start, end=end)


def test_sentence_ending_punctuation_breaks_immediately():
    words = [_w("你好", 0.0, 0.5), _w("。", 0.5, 0.6), _w("今天", 0.7, 1.2)]
    lines = split_by_punctuation(words)
    assert len(lines) == 2
    assert lines[0].text == "你好"  # 句末標點被修掉


def test_question_mark_is_kept():
    """！？… 保留（語氣），。，、；：修掉。"""
    words = [_w("真的嗎", 0.0, 0.8), _w("？", 0.8, 0.9), _w("好", 1.0, 1.3)]
    lines = split_by_punctuation(words)
    assert lines[0].text == "真的嗎？"


def test_comma_needs_ten_chars_to_break():
    """逗頓標點要累積滿 10 字才斷，不然字幕會碎成一堆短行。"""
    short = [_w("好", 0.0, 0.2), _w("，", 0.2, 0.3), _w("然後呢", 0.4, 1.0)]
    assert len(split_by_punctuation(short)) == 1  # 只有 1 字，不斷

    long = [_w("今天天氣真的很好", 0.0, 1.5), _w("，", 1.5, 1.6), _w("我們出去玩", 1.7, 2.5)]
    assert len(split_by_punctuation(long)) == 2  # 8 字 + 逗號 → 滿 10 字條件


def test_long_run_without_punctuation_is_force_broken():
    """22 字兜底：whisper 常常整段不給標點。"""
    words = [_w("字", i * 0.2, i * 0.2 + 0.15) for i in range(30)]
    lines = split_by_punctuation(words)
    assert len(lines) >= 2
    assert all(len(line.text) <= 24 for line in lines)


def test_long_pause_breaks_the_line():
    """詞間隔 > 0.6s 視為換句。"""
    words = [_w("你好", 0.0, 0.5), _w("嗨", 2.0, 2.3)]  # 間隔 1.5s
    assert len(split_by_punctuation(words)) == 2


def test_decimal_point_does_not_break():
    """半形句點不收（避免 3.14 被切成兩句）。"""
    words = [_w("圓周率是3", 0.0, 1.0), _w(".", 1.0, 1.1), _w("14", 1.1, 1.5)]
    assert len(split_by_punctuation(words)) == 1


def test_empty_input():
    assert split_by_punctuation([]) == []
```

- [ ] **Step 4: 跑測試確認失敗**

Run: `uv run pytest tests/test_asr.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'backend.asr.whisper'`

- [ ] **Step 5: 實作 whisper.py**

斷句規則照抄 Anri 的 `whisper_asr.py:28-65`（他實跑調出來的）：句末標點立刻斷、逗頓標點累積滿 10 字才斷、22 字強制斷、詞間隔 >0.6s 斷、行尾修掉逗頓與句號但保留 `！？…`、不收半形句點。

```python
# backend/asr/whisper.py
"""faster-whisper ASR + 標點優先的中文斷句。

斷句演算法搬自 Anri 的 backend/providers/whisper_asr.py:28-65 —— 那是他用真實
直播實跑調出來的：句末標點立刻斷、逗頓標點累積滿 10 字才斷、22 字兜底強制斷、
詞間隔 > 0.6s 斷。這些常數不要憑感覺改。
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from backend.asr.models import AnnotatedTranscript, TranscriptSegment

SPEAKER = "主播"

SENTENCE_END = "。！？…!?"      # 立刻斷句
CLAUSE_END = "，、；：,;:"       # 累積滿 MIN_CLAUSE_CHARS 才斷
MIN_CLAUSE_CHARS = 10
MAX_CHARS = 22                  # 兜底：whisper 常整段不給標點
MAX_PAUSE = 0.6                 # 詞間隔超過就換句
TRIM_TRAILING = "。，、；：,;:"  # 行尾修掉（！？… 保留，那是語氣）


@dataclass(frozen=True)
class Word:
    word: str
    start: float
    end: float


class ASRProvider(Protocol):
    def transcribe(
        self, video: Path, on_progress: Callable[[float, float], None] | None = None
    ) -> AnnotatedTranscript: ...


def split_by_punctuation(words: list[Word]) -> list[TranscriptSegment]:
    """word-level timestamp → 斷好行的逐字稿。純函式。"""
    lines: list[TranscriptSegment] = []
    buf: list[Word] = []

    def flush() -> None:
        if not buf:
            return
        text = "".join(w.word for w in buf).strip()
        text = text.rstrip(TRIM_TRAILING)
        if text:
            lines.append(
                TranscriptSegment(
                    start=round(buf[0].start, 2),
                    end=round(buf[-1].end, 2),
                    speaker=SPEAKER,
                    text=text,
                )
            )
        buf.clear()

    for i, w in enumerate(words):
        if buf and w.start - buf[-1].end > MAX_PAUSE:
            flush()
        buf.append(w)

        token = w.word.strip()
        chars = len("".join(x.word for x in buf).strip())

        if any(c in SENTENCE_END for c in token):
            flush()
        elif any(c in CLAUSE_END for c in token) and chars >= MIN_CLAUSE_CHARS:
            flush()
        elif chars >= MAX_CHARS:
            flush()

    flush()
    return lines


class FasterWhisperASR:
    """本機 CPU 轉錄。small / int8 / greedy —— 速度與品質的平衡點（Anri 實跑選的）。"""

    def __init__(self, model_size: str = "small") -> None:
        self.model_size = model_size

    def transcribe(
        self, video: Path, on_progress: Callable[[float, float], None] | None = None
    ) -> AnnotatedTranscript:
        from faster_whisper import WhisperModel

        model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
        segments, info = model.transcribe(
            str(video),
            language="zh",
            beam_size=1,               # greedy，比 beam 5 快 2-3 倍
            vad_filter=True,           # 跳過靜音
            word_timestamps=True,
            initial_prompt="以下是台灣直播主的繁體中文直播內容。",  # 誘導繁體
        )

        words: list[Word] = []
        for seg in segments:
            for w in seg.words or []:
                words.append(Word(word=w.word, start=w.start, end=w.end))
            if on_progress:
                on_progress(seg.end, info.duration)

        return AnnotatedTranscript(segments=split_by_punctuation(words))
```

- [ ] **Step 6: 跑測試確認通過**

Run: `uv run pytest tests/test_asr.py -v`
Expected: 7 passed

- [ ] **Step 7: 真的跑一次 ASR（8 分鐘片段）**

```bash
time uv run python -c "
from pathlib import Path
from backend.asr.whisper import FasterWhisperASR
t = FasterWhisperASR().transcribe(Path('.local/testdata/clip8min.mp4'))
print(f'{len(t.segments)} 句')
for s in t.segments[:8]:
    print(f'  [{s.start:6.1f}-{s.end:6.1f}] {s.text}')
import json
Path('tests/fixtures/transcript_sample.json').write_text(
    t.model_dump_json(indent=2), encoding='utf-8')
print('已存 fixture')
"
```

Expected: 幾十到上百句繁體中文。第一次跑會下載 whisper small 模型（數百 MB）。8 分鐘影片約需 4–8 分鐘。

**檢查點：** 逐字稿內容要看得懂、時間戳要對得上。若整段是簡體或亂碼，`initial_prompt` 沒生效，停下來檢查。

- [ ] **Step 8: Commit**

```bash
git add pyproject.toml uv.lock backend/asr tests/test_asr.py tests/fixtures/transcript_sample.json
git commit -m "feat(asr): add faster-whisper with punctuation-first segmentation

斷句演算法搬自 Anri（句末標點立刻斷、逗頓滿 10 字才斷、22 字兜底、
0.6s 停頓斷）——那是他用真實直播實跑調出來的常數。"
```

---

### Task 3: 反應型訊號

改寫 Anri 的 `signals.py` 吃我們的 `AudienceEvent`。**只保留 chat_velocity 與 keyword_density** —— gift 沒有資料來源（設計 §6.2.2）。

**Files:**
- Create: `backend/signals/__init__.py`、`backend/signals/models.py`、`backend/signals/reaction.py`、`backend/signals/merge.py`
- Create: `tests/test_signals.py`

**Interfaces:**
- Consumes: `backend.ingest.events.AudienceEvent`
- Produces:
  - `SignalEvidence`：`signal: str`、`detail: str`、`ratio: float|None`、`window_start: float|None`、`window_end: float|None`
  - `CandidateWindow`：`start: float`、`end: float`、`score: float`、`evidence: list[SignalEvidence]`
  - `detect_reaction_windows(events, duration_sec) -> list[CandidateWindow]`
  - `detect_singing_windows(sings: list[SingingAnalysis]) -> list[CandidateWindow]`
  - `merge_windows(windows) -> list[CandidateWindow]`
  - `chat_reaction_strength(events, duration_sec, start, end) -> float`

- [ ] **Step 1: 寫失敗的測試**

```python
# tests/test_signals.py
import pytest

from backend.ingest.events import AudienceEvent, AudienceEventKind
from backend.signals.merge import merge_windows
from backend.signals.models import CandidateWindow, SignalEvidence
from backend.signals.reaction import chat_reaction_strength, detect_reaction_windows


def _chat(at_s: float, text: str = "hi", i: int = 0) -> AudienceEvent:
    return AudienceEvent(
        event_id=f"e{at_s}-{i}", at_ms=int(at_s * 1000),
        kind=AudienceEventKind.CHAT, text=text, author="u",
    )


def test_no_peak_in_uniform_traffic():
    """均勻的聊天流量不該產生任何峰值 —— 這正是 Anri 的假 log 過不了門檻的原因。"""
    events = [_chat(t, i=i) for i, t in enumerate(range(0, 600, 10))]
    assert detect_reaction_windows(events, 600.0) == []


def test_chat_burst_is_detected():
    """基線 1 則/bucket，某個 bucket 塞 8 則 → 8 倍基線且 >= MIN_PEAK_EVENTS。"""
    events = [_chat(t, i=i) for i, t in enumerate(range(0, 600, 10))]
    events += [_chat(305.0 + j * 0.5, i=100 + j) for j in range(8)]  # bucket 30

    windows = detect_reaction_windows(events, 600.0)

    assert len(windows) == 1
    w = windows[0]
    assert w.start == pytest.approx(275.0)  # 300 - PRE_ROLL(25)
    assert w.end == pytest.approx(320.0)    # 300 + BUCKET(10) + POST_ROLL(10)
    assert w.evidence[0].signal == "chat_velocity"


def test_sparse_burst_below_absolute_floor_is_ignored():
    """3 則就算是基線的 3 倍，也不算峰值 —— MIN_PEAK_EVENTS=5 擋掉零星活動。"""
    events = [_chat(t, i=i) for i, t in enumerate(range(0, 600, 10))]
    events += [_chat(305.0 + j * 0.5, i=100 + j) for j in range(3)]
    assert detect_reaction_windows(events, 600.0) == []


def test_no_gift_signal_exists():
    """gift_burst 已移除 —— 真實 log 完全沒有禮物事件（設計 §6.2.2）。"""
    events = [_chat(t, i=i) for i, t in enumerate(range(0, 600, 10))]
    events += [_chat(305.0 + j * 0.5, i=100 + j) for j in range(8)]
    for w in detect_reaction_windows(events, 600.0):
        for e in w.evidence:
            assert e.signal != "gift_burst"


def test_laugh_keywords_produce_their_own_signal():
    events = [_chat(t, i=i) for i, t in enumerate(range(0, 600, 10))]
    events += [_chat(305.0 + j * 0.5, text="笑死", i=100 + j) for j in range(6)]

    windows = detect_reaction_windows(events, 600.0)

    signals = {e.signal for w in windows for e in w.evidence}
    assert "keyword_density" in signals


def test_merge_windows_adds_resonance_bonus():
    """兩路訊號重疊 → 分數取高者 +1（多訊號共振）。"""
    a = CandidateWindow(start=0, end=30, score=5.0,
                        evidence=[SignalEvidence(signal="chat_velocity", detail="")])
    b = CandidateWindow(start=20, end=50, score=3.0,
                        evidence=[SignalEvidence(signal="keyword_density", detail="")])

    merged = merge_windows([a, b])

    assert len(merged) == 1
    assert merged[0].start == 0 and merged[0].end == 50
    assert merged[0].score == 6.0          # max(5, 3) + 1
    assert len(merged[0].evidence) == 2    # evidence 原樣保留、串接


def test_merge_keeps_disjoint_windows_apart():
    a = CandidateWindow(start=0, end=30, score=5.0, evidence=[])
    b = CandidateWindow(start=100, end=130, score=3.0, evidence=[])
    assert len(merge_windows([a, b])) == 2


def test_chat_reaction_strength():
    """區間內的聊天密度 / 全場密度，3 倍基線為滿分。"""
    events = [_chat(t, i=i) for i, t in enumerate(range(0, 600, 10))]  # 全場 0.1 則/秒
    assert chat_reaction_strength(events, 600.0, 0.0, 100.0) == pytest.approx(0.33, abs=0.05)
    assert chat_reaction_strength([], 600.0, 0.0, 100.0) == 0.0
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_signals.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: 實作 models.py**

```python
# backend/signals/models.py
from __future__ import annotations

from pydantic import BaseModel


class SignalEvidence(BaseModel):
    signal: str  # chat_velocity / keyword_density / content_llm / singing
    detail: str
    ratio: float | None = None
    # 該訊號自身研判出的原始區間（未經 merge_windows 聯集擴張）。
    # merge 時 evidence 物件原樣保留，所以合併後仍能還原「唱歌實際唱到哪」。
    window_start: float | None = None
    window_end: float | None = None


class CandidateWindow(BaseModel):
    start: float
    end: float
    score: float
    evidence: list[SignalEvidence]


class SingingAnalysis(BaseModel):
    """唱歌區間（LLM 讀逐字稿判斷；無音訊層分析）。

    Anri 曾實作音訊分析（YIN 基頻）並實測失敗作廢：語音與非語音的分離度最高
    只有 4.3%，且週期性在原理上分不出「有人在唱歌」與「有背景音樂在播」。
    不要再走那條路。
    """

    start: float
    end: float
    song: str | None = None
    artist: str | None = None
    confidence: float = 0.0
    song_confidence: float = 0.0
    section: str | None = None
    catchy_score: float = 0.0
    lyric_evidence: str = ""
    reason: str = ""
```

- [ ] **Step 4: 實作 merge.py**

```python
# backend/signals/merge.py
from __future__ import annotations

from backend.signals.models import CandidateWindow


def merge_windows(windows: list[CandidateWindow]) -> list[CandidateWindow]:
    """重疊視窗合併：分數取最高者，每多一路重疊訊號 +1（多訊號共振加成）。

    evidence 物件原樣保留、只是串接進同一個 list —— 這讓合併後仍能還原
    每一路訊號「未經聯集」的原始區間（見 SignalEvidence.window_start/end）。
    """
    if not windows:
        return []
    windows = sorted(windows, key=lambda w: w.start)
    merged = [windows[0]]
    for w in windows[1:]:
        last = merged[-1]
        if w.start <= last.end:
            merged[-1] = CandidateWindow(
                start=last.start,
                end=max(last.end, w.end),
                score=round(max(last.score, w.score) + 1.0, 1),
                evidence=last.evidence + w.evidence,
            )
        else:
            merged.append(w)
    return merged
```

- [ ] **Step 5: 實作 reaction.py**

```python
# backend/signals/reaction.py
"""反應型訊號：chat 速度與笑聲關鍵字 —— 一律相對主播自身基線。

改寫自 Anri 的 backend/core/signals.py，兩處差異：

1. **移除 gift_burst**。實測兩支真實 Kibana log 完全沒有禮物事件（只匯出了
   chat worker 的 log），這一路沒有資料來源（設計 §6.2.2）。
2. 吃我們的 AudienceEvent（at_ms / kind / text），不是他的 NormalizedSession。

門檻（BUCKET_SEC / PEAK_RATIO / MIN_PEAK_EVENTS）實測在真實 log 上有效：
抓到 20 / 18 個峰值，MIN_PEAK_EVENTS=5 精確地把 69 個雜訊候選收斂成 20 個。
不要憑感覺改這些常數。
"""
from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from statistics import median

from backend.ingest.events import AudienceEvent, AudienceEventKind
from backend.signals.merge import merge_windows
from backend.signals.models import CandidateWindow, SignalEvidence

BUCKET_SEC = 10.0
PEAK_RATIO = 3.0
PRE_ROLL = 25.0   # 觀眾反應落後真實爆點，視窗往回推
POST_ROLL = 10.0
MIN_PEAK_EVENTS = 5  # 絕對量門檻：擋掉零星常態活動被 floor 基線誤判為爆點

LAUGH_KEYWORDS = ["哈哈", "笑死", "www", "草", "XD", "太扯", "誇張", "666"]


def _at_s(e: AudienceEvent) -> float:
    return e.at_ms / 1000.0


def _bucket_counts(
    events: Sequence[AudienceEvent],
    duration_sec: float,
    predicate: Callable[[AudienceEvent], bool],
) -> list[float]:
    n = max(1, math.ceil(duration_sec / BUCKET_SEC))
    counts = [0.0] * n
    for e in events:
        t = _at_s(e)
        if predicate(e) and 0 <= t <= duration_sec:
            counts[min(int(t // BUCKET_SEC), n - 1)] += 1.0
    return counts


def _peaks(
    counts: list[float],
    duration: float,
    signal: str,
    describe: Callable[[float, float, float, float], str],
) -> list[CandidateWindow]:
    nonzero = [c for c in counts if c > 0]
    if len(nonzero) < 3:
        return []
    base = max(median(counts), 1.0)
    windows: list[CandidateWindow] = []
    for i, c in enumerate(counts):
        ratio = c / base
        if ratio >= PEAK_RATIO and c >= MIN_PEAK_EVENTS:
            t0 = i * BUCKET_SEC
            windows.append(
                CandidateWindow(
                    start=max(0.0, t0 - PRE_ROLL),
                    end=min(duration, t0 + BUCKET_SEC + POST_ROLL),
                    score=round(ratio, 1),
                    evidence=[
                        SignalEvidence(
                            signal=signal,
                            ratio=round(ratio, 1),
                            detail=describe(t0, c, base, ratio),
                        )
                    ],
                )
            )
    return windows


def detect_reaction_windows(
    events: Sequence[AudienceEvent], duration_sec: float
) -> list[CandidateWindow]:
    is_chat = lambda e: e.kind is AudienceEventKind.CHAT  # noqa: E731
    chat = _bucket_counts(events, duration_sec, is_chat)
    laugh = _bucket_counts(
        events,
        duration_sec,
        lambda e: is_chat(e) and bool(e.text) and any(k in e.text for k in LAUGH_KEYWORDS),
    )

    windows: list[CandidateWindow] = []
    windows += _peaks(
        chat, duration_sec, "chat_velocity",
        lambda t, c, b, r: f"第 {int(t)}s 起 10 秒內 chat {int(c)} 則，為基線 {b:.1f} 的 {r:.1f} 倍",
    )
    windows += _peaks(
        laugh, duration_sec, "keyword_density",
        lambda t, c, b, r: f"第 {int(t)}s 起 10 秒內笑聲留言 {int(c)} 則，為基線 {b:.1f} 的 {r:.1f} 倍",
    )
    return merge_windows(windows)


def chat_reaction_strength(
    events: Sequence[AudienceEvent], duration_sec: float, start: float, end: float
) -> float:
    """該區間的聊天反應強度（0–1）：區間內密度 / 全場密度，3 倍基線為滿分。"""
    chats = [e for e in events if e.kind is AudienceEventKind.CHAT]
    if not chats or duration_sec <= 0 or end <= start:
        return 0.0
    overall = len(chats) / duration_sec
    inside = sum(1 for e in chats if start <= _at_s(e) <= end) / (end - start)
    if overall <= 0:
        return 0.0
    return round(min(inside / overall / 3.0, 1.0), 2)


def detect_singing_windows(sings: list[SingingAnalysis]) -> list[CandidateWindow]:
    """唱歌區間 → 候選視窗。分數 = 5 + catchy_score × 5（落在 5–10，與其他訊號同量級）。

    window_start / window_end 必須填 —— 那是 singing_bounds() 用來「硬夾界」的依據：
    LLM 可能把唱完歌回頭講話的部分也剪進去，程式層要能夾回實際唱歌的區間。
    merge_windows 合併時 evidence 物件原樣保留，所以這兩個欄位在合併後仍然可靠。
    """
    windows: list[CandidateWindow] = []
    for s in sings:
        song = f"《{s.song}》" if s.song else "（歌名未辨識）"
        section = f"，{s.section}" if s.section else ""
        detail = (
            f"第 {int(s.start)}s 起 {int(s.end - s.start)} 秒為唱歌段落{section}"
            f"：{song}；判斷依據：{s.lyric_evidence}"
        )
        windows.append(
            CandidateWindow(
                start=s.start,
                end=s.end,
                score=round(5.0 + s.catchy_score * 5.0, 1),
                evidence=[
                    SignalEvidence(
                        signal="singing",
                        detail=detail,
                        ratio=round(s.catchy_score, 2),
                        window_start=s.start,
                        window_end=s.end,
                    )
                ],
            )
        )
    return windows
```

`reaction.py` 的 import 要加 `SingingAnalysis`：

```python
from backend.signals.models import CandidateWindow, SignalEvidence, SingingAnalysis
```

- [ ] **Step 6: 跑測試確認通過**

Run: `uv run pytest tests/test_signals.py -v`
Expected: 8 passed

- [ ] **Step 7: 用真實 log 回歸驗證（必須抓到 20 / 18 個峰值）**

```bash
uv run python -c "
from pathlib import Path
from backend.ingest.chat_log import AutoDetectChatLogReader
from backend.signals.reaction import detect_reaction_windows

DATA = Path.home() / 'langlive-hackathon-data'
for vid, dur_ms in (('3654414', 4_438_633), ('6910008', 4_489_233)):
    r = AutoDetectChatLogReader().read(DATA / f'{vid}_log.csv', video_duration_ms=dur_ms)
    w = detect_reaction_windows(r.events, dur_ms / 1000)
    print(f'{vid}: {len(w)} 個候選視窗')
    for x in sorted(w, key=lambda x: -x.score)[:3]:
        print(f'  [{int(x.start//60)}:{int(x.start%60):02d}] score={x.score}  {x.evidence[0].detail}')
"
```

Expected: 峰值數與 Phase 1 的實測一致（合併後會少於 20/18，因為相鄰視窗會合併）。

- [ ] **Step 8: Commit**

```bash
git add backend/signals tests/test_signals.py
git commit -m "feat(signals): add reaction-type signals (chat only)

改寫自 Anri 的 signals.py，兩處差異：移除 gift_burst（真實 log 完全沒有
禮物事件），改吃我們的 AudienceEvent。

門檻（bucket 10s / ratio>=3 / count>=5）實測在真實 log 上有效，不改。"
```

---

### Task 4: LLM client（LiteLLM gateway）

**Files:**
- Modify: `pyproject.toml`（加 `openai`）
- Create: `backend/llm/__init__.py`、`backend/llm/client.py`
- Create: `tests/test_llm_client.py`

**Interfaces:**
- Produces:
  - `LLMProvider` protocol：`complete_json(system: str, user: str) -> dict`
  - `GatewayLLM(model: str | None = None)`：讀 `OPENAI_BASE_URL` / `OPENAI_API_KEY` / `OPENAI_MODEL`
  - `FakeLLM(responses: list[dict])`：測試用，不打網路

- [ ] **Step 1: 加依賴**

```bash
uv add openai
```

- [ ] **Step 2: 寫測試**

```python
# tests/test_llm_client.py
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

    out = GatewayLLM().complete_json(
        "你只回 JSON。", '回傳 {"ok": true}'
    )
    assert out.get("ok") is True
```

- [ ] **Step 3: 實作**

```python
# backend/llm/client.py
"""LLM adapter：公司內部 LiteLLM gateway（OpenAI 相容協議）。

設定在 .env：
    OPENAI_BASE_URL=https://xlab-test.cmoney.tw/litellm/v1
    OPENAI_API_KEY=<virtual key>
    OPENAI_MODEL=gpt-5.4

不需要 kubectl port-forward —— gateway 有對外 HTTPS endpoint。
（Anri 的 README 用 port-forward + IPv6 是因為他沒發現有對外 URL。）

要換模型（例如拿 gemini-2.5-flash 比較選段品質）只需改 OPENAI_MODEL，
gateway 後面有 16 個模型可選。
"""
from __future__ import annotations

import json
import os
from typing import Protocol


class LLMProvider(Protocol):
    def complete_json(self, system: str, user: str) -> dict: ...


class GatewayLLM:
    def __init__(self, model: str | None = None) -> None:
        from openai import OpenAI

        self.client = OpenAI()  # 讀 OPENAI_API_KEY / OPENAI_BASE_URL
        self.model = model or os.environ.get("OPENAI_MODEL", "gpt-5.4")

    def complete_json(self, system: str, user: str) -> dict:
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            response_format={"type": "json_object"},
        )
        return json.loads(resp.choices[0].message.content)


class FakeLLM:
    """測試用：依序吐出預先排好的回應，並記錄收到的 prompt。"""

    def __init__(self, responses: list[dict]) -> None:
        self._responses = list(responses)
        self.calls: list[tuple[str, str]] = []

    def complete_json(self, system: str, user: str) -> dict:
        self.calls.append((system, user))
        assert self._responses, "FakeLLM 的回應用完了"
        return self._responses.pop(0)
```

- [ ] **Step 4: 註冊 gateway marker（避免預設跑網路測試）**

在 `pyproject.toml` 的 `[tool.pytest.ini_options]` 加：

```toml
markers = ["gateway: 會真的打 LLM gateway（需要網路與 key）"]
addopts = "-m 'not gateway'"
```

- [ ] **Step 5: 跑測試**

```bash
uv run pytest tests/test_llm_client.py -v          # 跳過 gateway 測試
uv run pytest tests/test_llm_client.py -v -m gateway  # 真的打 gateway
```

Expected: 前者 3 passed / 1 deselected；後者 1 passed（確認 key 還有效）

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml uv.lock backend/llm tests/test_llm_client.py
git commit -m "feat(llm): add LiteLLM gateway adapter

走對外 HTTPS，不需要 kubectl port-forward。換模型只要改 OPENAI_MODEL
（gateway 後面有 16 個模型，含 gemini-2.5-flash 可拿來比較選段品質）。

真的打 gateway 的測試用 -m gateway 才跑，預設跳過。"
```

---

### Task 5: Agents（Analyst / SongScout / Director / Reviewer）

搬 Anri 的 4 支 agent。**這些 prompt 是資產，不是程式碼** —— 它們是用真實資料調過很多輪的（Reviewer 的「攔出包不追求完美」定位、SongScout 的「ASR 辨識差正是線索」洞見）。照抄，只做一處實質改動：**移除 BGM**。

**Files:**
- Create: `backend/llm/agents/__init__.py`、`base.py`、`analyst.py`、`song_scout.py`、`director.py`、`reviewer.py`
- Create: `tests/test_agents.py`

**Interfaces:**
- Consumes: `backend.llm.client.LLMProvider`、`backend.asr.models.AnnotatedTranscript`、`backend.signals.models.*`
- Produces（**方法名與 JSON key 都以 Anri 的實作為準，不要改**）：
  - `Agent.ask(user, system=None) -> dict`（單次重試）
  - `Analyst.analyze(transcript) -> list[CandidateWindow]` — LLM 回 `{"segments": [{start, end, topic, score, reason}]}`
  - `SongScout.scout(transcript) -> list[dict]` — LLM 回 `{"singing": [{start, end, confidence, song, artist, song_confidence, section, catchy, lyric_evidence, reason}]}`
  - `Director.plan(transcript, windows, duration_sec, assets, max_clips=5) -> list[ClipPlan]`
  - `Director.revise(transcript, plan, verdict, ...)`、`Director.regen_field(field, plan, transcript, ...)`
  - `Reviewer.review(plan, transcript) -> GateVerdict` — LLM 回 `{"passed": bool, "issues": [...], "notes": "..."}`

- [ ] **Step 1: 搬檔案**

```bash
A=../anri-hackathon/backend/agents
cp $A/base.py $A/analyst.py $A/song_scout.py $A/director.py $A/reviewer.py backend/llm/agents/
touch backend/llm/agents/__init__.py
```

- [ ] **Step 2: 改 import 與型別來源**

四支檔案的 import 一律改成我們的模組：

```python
# 舊
from backend.models import AnnotatedTranscript, CandidateWindow, ClipPlan, ...
from backend.core.asset_library import AssetLibrary
from backend.core.clip_planning import CONTEXT_PAD, REVISE_PAD, parse_style_plan, singing_bounds
from backend.providers.openai_llm import OpenAILLM

# 新
from backend.asr.models import AnnotatedTranscript
from backend.signals.models import CandidateWindow, SignalEvidence, SingingAnalysis
from backend.planning.models import ClipPlan, ClipSegment, GateVerdict
from backend.planning.validate import CONTEXT_PAD, REVISE_PAD, parse_style_plan, singing_bounds
from backend.llm.client import GatewayLLM, LLMProvider
```

`base.py` 的 `OpenAILLM()` 改成 `GatewayLLM()`。

- [ ] **Step 3: 從 Director 的 prompt 移除 BGM（本 Phase 唯一的實質改動）**

在 `backend/llm/agents/director.py` 的 `SYSTEM` 字串中：

1. **刪掉規則 6 整條**：
   ```
   6. bgm：原音沒有背景音樂（純講話）時，從清單選一首符合 style 的 BGM id；原音已有音樂（唱歌、放歌）時必須為 null 以免打架。
   ```
   並把後續的規則 7、8 重新編號為 6、7。

2. **回傳 JSON 的範例中刪掉 `bgm` 那一行**：
   ```
    "overlay_cues": [{"t": 秒, "kind": "sticker"或"effect", "asset": "素材id", "duration": 秒}],
    "bgm": "素材id" 或 null}     ← 刪掉 "bgm" 這個 key，前一行的逗號改成 }
   ```

3. `REGEN_SYSTEM` 與 `REVISE_SYSTEM` 中若提及 BGM，一併移除。

4. 素材清單（餵給 prompt 的 menu）只給貼圖與特效，不給 BGM —— 見 Step 4。

**為什麼要動 prompt 而不是產出後忽略：** 讓 LLM 為一個永遠不會被使用的欄位做決策，只是浪費 token 並增加它產出格式錯誤的機會。

- [ ] **Step 4: 寫 asset menu（餵給 Director 的素材清單）**

```python
# backend/llm/agents/assets.py
"""餵給 Director 的可用素材清單。

只有貼圖與畫面特效 —— 本版不做 BGM（設計 §13）。

特效只給 vfx-bloom / vfx-shake 兩支：Anri 的 prompt 規則寫的是「不可思議時刻放
glow、高能時刻放 shake」，這兩支正好對應。catalog 裡另外 5 支（閃光/故障雜訊/
馬賽克/掃描線/推鏡衝擊）留給人在剪輯台自己加，AI 不主動用。
"""
from __future__ import annotations

from backend.catalog.stickers import load_stickers

# Anri prompt 的 glow / shake → 我們 catalog 的 id
AI_EFFECTS: dict[str, str] = {
    "vfx-bloom": "畫面提亮光暈（不可思議、奇蹟時刻）",
    "vfx-shake": "畫面震動（高能、爆笑時刻）",
}


def asset_menu() -> str:
    """格式化成 prompt 用的素材清單。"""
    lines: list[str] = []
    for s in load_stickers():
        lines.append(f"- {s.id}（貼圖，{s.category}）：{s.name}")
    for eid, desc in AI_EFFECTS.items():
        lines.append(f"- {eid}（特效）：{desc}")
    return "\n".join(lines)


def asset_ids() -> set[str]:
    """白名單：Director 只能從這裡選 id，其餘一律被 validate 丟掉。"""
    return {s.id for s in load_stickers()} | set(AI_EFFECTS)
```

- [ ] **Step 5: 寫測試（用 FakeLLM，不打網路）**

```python
# tests/test_agents.py
import json

from backend.llm.agents.assets import AI_EFFECTS, asset_ids, asset_menu
from backend.llm.agents.director import SYSTEM as DIRECTOR_SYSTEM


def test_director_prompt_has_no_bgm():
    """本版不做 BGM。讓 LLM 為一個不會被用的欄位做決策只是浪費 token。"""
    assert "bgm" not in DIRECTOR_SYSTEM.lower()
    assert "BGM" not in DIRECTOR_SYSTEM


def test_director_prompt_still_has_the_core_rules():
    """移除 BGM 時不小心砍掉別的規則就完了 —— 這些是調過很多輪的資產。"""
    for keeper in ("segments", "highlight_words", "overlay_cues",
                   "style", "clip_type", "usable", "語句邊界"):
        assert keeper in DIRECTOR_SYSTEM


def test_asset_menu_has_stickers_and_two_effects():
    menu = asset_menu()
    assert "laugh_tears" in menu
    assert "vfx-bloom" in menu
    assert "vfx-shake" in menu
    assert "bgm" not in menu.lower()


def test_asset_ids_is_the_whitelist():
    ids = asset_ids()
    assert "laugh_tears" in ids
    assert "vfx-bloom" in ids
    assert len(ids) == 14  # 12 貼圖 + 2 特效


def test_ai_effects_exist_in_the_catalog():
    """AI 會挑的特效 id 必須真的在 catalog 裡，否則 render 時查不到。"""
    from backend.catalog.vfx import load_vfx

    catalog_ids = {v.id for v in load_vfx()}
    for eid in AI_EFFECTS:
        assert eid in catalog_ids
```

- [ ] **Step 6: 跑測試**

Run: `uv run pytest tests/test_agents.py -v`
Expected: 5 passed

- [ ] **Step 7: Commit**

```bash
git add backend/llm/agents tests/test_agents.py
git commit -m "feat(llm): port anri's four agents

Analyst / SongScout / Director / Reviewer。這些 prompt 是資產不是程式碼——
Reviewer 的「攔出包不追求完美」定位、SongScout 的「ASR 對唱歌辨識差正是線索」
洞見，都是用真實資料調過很多輪的。照抄。

唯一的實質改動：從 Director 的 prompt 移除 BGM（規則 6 與回傳欄位）。本版不做
BGM，讓 LLM 為一個不會被使用的欄位做決策只是浪費 token 並增加出錯機會。"
```

---

### Task 6: LLM 輸出的規則驗證層

搬 Anri 的 `clip_planning.py`。這是「LLM 不能直接控制 ffmpeg」原則的具體實作：切點對齊語句、尾勁、唱歌硬夾界、素材白名單。

**Files:**
- Create: `backend/planning/__init__.py`、`backend/planning/models.py`、`backend/planning/validate.py`
- Create: `tests/test_planning_validate.py`

**Interfaces:**
- Produces:
  - `ClipSegment`：`start: float`、`end: float`
  - `OverlayCue`：`t: float`、`kind: Literal["sticker","effect"]`、`asset: str`、`duration: float = 2.0`
  - `ClipPlan`：`clip_id`、`segments`、`clip_type`、`style`、`title`、`hashtags`、`reason`、`highlight_words`、`overlay_cues`、`source_window`
  - `GateVerdict`：`passed: bool`、`reason: str`
  - `snap_to_sentences(transcript, start, end) -> tuple[float, float]`
  - `singing_bounds(window) -> tuple[float, float] | None`
  - `parse_style_plan(result, transcript, duration_sec, clip_id, source_window, asset_ids) -> ClipPlan | None`
  - 常數：`CONTEXT_PAD=60.0`、`REVISE_PAD=120.0`、`MIN_LEN=15.0`、`MAX_LEN=120.0`、`SNAP_TOLERANCE=8.0`、`TAIL_PAD=0.6`、`MIN_SEG_LEN=8.0`、`MAX_SEGMENTS=4`

**注意：`ClipPlan` 不再有 `bgm` 欄位。**

- [ ] **Step 1: 寫測試**

```python
# tests/test_planning_validate.py
import pytest

from backend.asr.models import AnnotatedTranscript, TranscriptSegment
from backend.planning.validate import parse_style_plan, snap_to_sentences
from backend.signals.models import CandidateWindow, SignalEvidence

TRANSCRIPT = AnnotatedTranscript(segments=[
    TranscriptSegment(start=0.0, end=5.0, speaker="主播", text="大家好今天要來聊一件事"),
    TranscriptSegment(start=5.0, end=12.0, speaker="主播", text="其實我昨天遇到超扯的狀況"),
    TranscriptSegment(start=12.0, end=22.0, speaker="主播", text="我走在路上結果被搭訕了"),
    TranscriptSegment(start=22.0, end=35.0, speaker="主播", text="然後對方居然是我國小同學"),
    TranscriptSegment(start=35.0, end=48.0, speaker="主播", text="真的太巧了我當場笑出來"),
])
WINDOW = CandidateWindow(start=0, end=48, score=5.0,
                         evidence=[SignalEvidence(signal="chat_velocity", detail="")])
ASSETS = {"laugh_tears", "heart", "vfx-bloom", "vfx-shake"}


def _plan(**over) -> dict:
    base = {
        "usable": True,
        "segments": [{"start": 5.0, "end": 40.0}],
        "clip_type": "retention", "style": "funny",
        "title": "被國小同學搭訕", "hashtags": ["#扯", "#巧合"],
        "reason": "完整的事件弧", "highlight_words": ["超扯", "笑出來"],
        "overlay_cues": [{"t": 2.0, "kind": "sticker", "asset": "laugh_tears", "duration": 2.0}],
    }
    base.update(over)
    return base


def test_unusable_plan_is_rejected():
    assert parse_style_plan(_plan(usable=False), TRANSCRIPT, 48.0, "c1", WINDOW, ASSETS) is None


def test_segments_snap_to_sentence_boundaries():
    """切點落在句中 → 往外擴到句界。開頭不可從話講到一半開始。"""
    plan = parse_style_plan(
        _plan(segments=[{"start": 7.0, "end": 30.0}]),  # 7.0 在句中（5-12）
        TRANSCRIPT, 48.0, "c1", WINDOW, ASSETS,
    )
    assert plan is not None
    assert plan.segments[0].start == 5.0   # 退到句首
    assert plan.segments[0].end >= 35.0    # 補到句尾 + TAIL_PAD


def test_too_short_plan_is_rejected():
    """總長 < MIN_LEN(15s) → 不成片。"""
    assert parse_style_plan(
        _plan(segments=[{"start": 0.0, "end": 5.0}]),
        TRANSCRIPT, 48.0, "c1", WINDOW, ASSETS,
    ) is None


def test_illegal_asset_id_is_dropped():
    """LLM 幻覺出不存在的素材 → 靜默丟掉，不讓它進 render。"""
    plan = parse_style_plan(
        _plan(overlay_cues=[
            {"t": 2.0, "kind": "sticker", "asset": "laugh_tears", "duration": 2.0},
            {"t": 3.0, "kind": "sticker", "asset": "st-does-not-exist", "duration": 2.0},
        ]),
        TRANSCRIPT, 48.0, "c1", WINDOW, ASSETS,
    )
    assert [c.asset for c in plan.overlay_cues] == ["laugh_tears"]


def test_cue_outside_the_finished_timeline_is_dropped():
    """overlay_cue 的 t 是成品時間。超出成品總長的丟掉。"""
    plan = parse_style_plan(
        _plan(segments=[{"start": 5.0, "end": 40.0}],  # 成品約 35s
              overlay_cues=[{"t": 999.0, "kind": "sticker", "asset": "heart", "duration": 2.0}]),
        TRANSCRIPT, 48.0, "c1", WINDOW, ASSETS,
    )
    assert plan.overlay_cues == []


def test_invalid_style_falls_back_to_theme():
    plan = parse_style_plan(
        _plan(style="nonsense"), TRANSCRIPT, 48.0, "c1", WINDOW, ASSETS
    )
    assert plan.style == "theme"


def test_highlight_words_capped_at_eight():
    plan = parse_style_plan(
        _plan(highlight_words=[f"詞{i}" for i in range(20)]),
        TRANSCRIPT, 48.0, "c1", WINDOW, ASSETS,
    )
    assert len(plan.highlight_words) == 8


def test_singing_window_hard_clamps_the_segments():
    """LLM 可能把「唱完歌回頭講話」剪進去。程式層硬夾在實際唱歌區間內。"""
    sing_window = CandidateWindow(
        start=0, end=48, score=8.0,
        evidence=[SignalEvidence(signal="singing", detail="",
                                 window_start=5.0, window_end=35.0)],
    )
    plan = parse_style_plan(
        _plan(segments=[{"start": 5.0, "end": 48.0}]),  # LLM 想剪到 48
        TRANSCRIPT, 48.0, "c1", sing_window, ASSETS,
    )
    assert plan is not None
    assert plan.segments[-1].end <= 35.0  # 被夾回唱歌區間
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_planning_validate.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: 實作 models.py**

```python
# backend/planning/models.py
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from backend.signals.models import CandidateWindow


class ClipSegment(BaseModel):
    start: float  # 來源時間
    end: float


class OverlayCue(BaseModel):
    t: float  # 相對成品開頭的秒數（成品時間）
    kind: Literal["sticker", "effect"]
    asset: str
    duration: float = 2.0


class ClipPlan(BaseModel):
    """Director 的導演腳本，經 parse_style_plan 驗證後的產物。

    沒有 bgm 欄位 —— 本版不做 BGM（設計 §13）。
    """

    clip_id: str
    segments: list[ClipSegment]
    clip_type: Literal["retention", "acquisition"]
    style: Literal["funny", "touching", "music", "theme", "hype"]
    title: str
    hashtags: list[str]
    reason: str
    highlight_words: list[str]
    overlay_cues: list[OverlayCue]
    source_window: CandidateWindow


class GateVerdict(BaseModel):
    """審片閘門的裁決。欄位以 Anri 的 Reviewer prompt 為準：
    回傳 {"passed": bool, "issues": [...], "notes": "..."}。
    """

    passed: bool
    issues: list[str] = []
    notes: str = ""
```

- [ ] **Step 4: 實作 validate.py**

搬自 Anri 的 `backend/core/clip_planning.py`，改動：

- import 改成我們的模組（`backend.asr.models` / `backend.signals.models` / `backend.planning.models`）
- **移除 `bgm` 的解析與傳遞**（`bgm = result.get("bgm")` 那兩行，以及 `ClipPlan(... bgm=bgm ...)`）

其餘（`CONTEXT_PAD` / `REVISE_PAD` / `MIN_LEN` / `MAX_LEN` / `SNAP_TOLERANCE` / `TAIL_PAD` / `MIN_SEG_LEN` / `MAX_SEGMENTS`、`snap_to_sentences`、`singing_bounds`、`parse_style_plan` 的邏輯）**一行都不要改** —— 那些常數與夾界規則是實跑調出來的。

- [ ] **Step 5: 跑測試確認通過**

Run: `uv run pytest tests/test_planning_validate.py -v`
Expected: 8 passed

- [ ] **Step 6: Commit**

```bash
git add backend/planning tests/test_planning_validate.py
git commit -m "feat(planning): port anri's LLM output validator

「LLM 不能直接控制 ffmpeg」原則的具體實作：切點對齊語句邊界、TAIL_PAD 尾勁、
唱歌區間硬夾界、素材 id 白名單、總長夾界。常數是實跑調出來的，不動。

移除 bgm 欄位（本版不做）。"
```

---

### Task 7: ★ ClipPlan → 多軌 Clip

**這是整個 Phase 的核心，也是唯一沒人做過的部分。** Anri 的輸出是「一份剪輯腳本」，我們的 domain 是「多軌時間軸」。

**關鍵洞察：Anri 的輸出已經內建了跟我們一樣的兩個時間座標系** ——
`segments[].start/end` 是**來源時間**，`overlay_cues[].t` 是**成品時間**。所以 mapping 是直接的，不需要重新計算座標。

**Files:**
- Create: `backend/planning/subtitles.py`
- Create: `backend/planning/to_clip.py`
- Create: `tests/test_subtitles.py`、`tests/test_to_clip.py`

**Interfaces:**
- Consumes: `ClipPlan`、`AnnotatedTranscript`、`backend.domain.clip.*`、`backend.domain.timeline.build_spans`
- Produces:
  - `derive_subtitle_items(transcript, segments, highlight_words) -> list[TextItem]`
  - `find_spans(text, words) -> list[TextSpan]`
  - `plan_to_clip(plan, transcript, clip_id, session_id) -> Clip`
  - `STYLE_TO_TEMPLATE: dict[str, str]`、`STYLE_TO_FILTER: dict[str, str | None]`

- [ ] **Step 1: 寫 subtitles 的測試**

```python
# tests/test_subtitles.py
import pytest

from backend.asr.models import AnnotatedTranscript, TranscriptSegment
from backend.domain.clip import VideoSegment
from backend.planning.subtitles import derive_subtitle_items, find_spans

TRANSCRIPT = AnnotatedTranscript(segments=[
    TranscriptSegment(start=0.0, end=5.0, speaker="主播", text="開場白不會被剪進去"),
    TranscriptSegment(start=10.0, end=14.0, speaker="主播", text="這句超扯的"),
    TranscriptSegment(start=14.0, end=18.0, speaker="主播", text="我當場笑出來"),
    TranscriptSegment(start=50.0, end=54.0, speaker="主播", text="後面這段也有被剪"),
    TranscriptSegment(start=90.0, end=95.0, speaker="主播", text="這句在剪掉的區間"),
])

# 兩段：來源 10-18（成品 0-8）與來源 50-54（成品 8-12）
SEGMENTS = [
    VideoSegment(id="s1", src_start=10.0, src_end=18.0),
    VideoSegment(id="s2", src_start=50.0, src_end=54.0),
]


def test_find_spans_locates_highlight_words():
    spans = find_spans("這句超扯的", ["超扯"])
    assert len(spans) == 1
    assert spans[0].start == 2
    assert spans[0].length == 2


def test_find_spans_ignores_words_not_present():
    assert find_spans("這句超扯的", ["不存在"]) == []


def test_find_spans_handles_multiple_words():
    spans = find_spans("超扯而且很好笑", ["超扯", "好笑"])
    assert [(s.start, s.length) for s in spans] == [(0, 2), (5, 2)]


def test_find_spans_does_not_overlap():
    """長詞優先，已標記的區段不重複標 —— 否則會產生巢狀的顏色標記。"""
    spans = find_spans("笑死我了", ["笑死", "笑"])
    assert len(spans) == 1
    assert spans[0].length == 2  # 只有「笑死」，不會再標一次「笑」


def test_subtitles_only_cover_the_kept_segments():
    """沒被剪進去的逐字稿不該出現字幕。"""
    items = derive_subtitle_items(TRANSCRIPT, SEGMENTS, [])
    texts = [i.text for i in items]
    assert "開場白不會被剪進去" not in texts
    assert "這句在剪掉的區間" not in texts
    assert texts == ["這句超扯的", "我當場笑出來", "後面這段也有被剪"]


def test_subtitles_are_on_the_finished_timeline():
    """字幕的 start/end 是成品時間，不是來源時間。"""
    items = derive_subtitle_items(TRANSCRIPT, SEGMENTS, [])
    # 來源 10-14 → 成品 0-4
    assert items[0].start == pytest.approx(0.0)
    assert items[0].end == pytest.approx(4.0)
    # 來源 14-18 → 成品 4-8
    assert items[1].start == pytest.approx(4.0)
    # 來源 50-54 → 成品 8-12（第二段接在第一段後面）
    assert items[2].start == pytest.approx(8.0)
    assert items[2].end == pytest.approx(12.0)


def test_subtitles_carry_highlight_spans():
    items = derive_subtitle_items(TRANSCRIPT, SEGMENTS, ["超扯"])
    assert items[0].spans[0].length == 2
    assert items[1].spans == []  # 這句沒有重點詞


def test_subtitles_are_plain_text_not_fancy_templates():
    """字幕是純文字（templateId=None），花字模板只用在標題。

    有模板時 spans 會失效（設計 §8.2），所以字幕不能用模板 —— 否則重點字就沒了。
    """
    for item in derive_subtitle_items(TRANSCRIPT, SEGMENTS, ["超扯"]):
        assert item.style.template_id is None
```

- [ ] **Step 2: 實作 subtitles.py**

```python
# backend/planning/subtitles.py
"""逐字稿 → 逐句可編輯的字幕 TextItem。

兩個要點：

1. **只保留被剪進去的句子**，並把時間從來源座標換算到成品座標。
   換算用 domain 的 build_spans / source_to_program（唯一真相來源）。

2. **字幕一律是純文字（templateId=None）**，不用花字模板。
   因為有模板時 spans（重點字）會失效（設計 §8.2）—— 而重點字正是字幕的重點。
   花字模板只用在標題（Task 7 的 plan_to_clip）。
"""
from __future__ import annotations

from backend.asr.models import AnnotatedTranscript
from backend.domain.clip import TextItem, TextSpan, TextStyle, VideoSegment
from backend.domain.timeline import build_spans, source_to_program

SUBTITLE_Y = 85.0  # 畫面下方（0..100，中心點）
SUBTITLE_X = 50.0


def find_spans(text: str, words: list[str]) -> list[TextSpan]:
    """在字幕文字中找出重點詞的字元範圍。

    長詞優先，且已標記的區段不重複標 —— 否則「笑死」與「笑」會產生巢狀標記。
    """
    spans: list[TextSpan] = []
    taken = [False] * len(text)

    for word in sorted({w for w in words if w}, key=len, reverse=True):
        start = 0
        while (idx := text.find(word, start)) != -1:
            end = idx + len(word)
            if not any(taken[idx:end]):
                spans.append(TextSpan(start=idx, length=len(word), color=HIGHLIGHT_COLOR))
                for i in range(idx, end):
                    taken[i] = True
            start = idx + 1

    return sorted(spans, key=lambda s: s.start)


HIGHLIGHT_COLOR = "#ffd93d"  # 重點字的預設色（暖黃，深色影片上讀得到）


def derive_subtitle_items(
    transcript: AnnotatedTranscript,
    segments: list[VideoSegment],
    highlight_words: list[str],
) -> list[TextItem]:
    """逐字稿 → 字幕 TextItem（成品時間軸）。"""
    spans_map = build_spans(segments)
    items: list[TextItem] = []

    for i, line in enumerate(transcript.segments):
        prog_start = source_to_program(spans_map, line.start)
        if prog_start is None:
            continue  # 這句沒被剪進去

        # 句尾可能落在段落之外（被切斷），夾到該段落的結尾
        prog_end = source_to_program(spans_map, line.end)
        if prog_end is None or prog_end <= prog_start:
            span = next(s for s in spans_map if s.src_start <= line.start < s.src_end)
            prog_end = span.prog_end

        items.append(
            TextItem(
                id=f"sub{i}",
                kind="text",
                start=round(prog_start, 2),
                end=round(prog_end, 2),
                text=line.text,
                x=SUBTITLE_X,
                y=SUBTITLE_Y,
                style=TextStyle(template_id=None, font_size=52),
                spans=find_spans(line.text, highlight_words),
            )
        )

    return items
```

- [ ] **Step 3: 跑 subtitles 測試**

Run: `uv run pytest tests/test_subtitles.py -v`
Expected: 8 passed

- [ ] **Step 4: 寫 to_clip 的測試**

```python
# tests/test_to_clip.py
import pytest

from backend.asr.models import AnnotatedTranscript, TranscriptSegment
from backend.planning.models import ClipPlan, ClipSegment, OverlayCue
from backend.planning.to_clip import STYLE_TO_FILTER, STYLE_TO_TEMPLATE, plan_to_clip
from backend.signals.models import CandidateWindow, SignalEvidence

TRANSCRIPT = AnnotatedTranscript(segments=[
    TranscriptSegment(start=10.0, end=14.0, speaker="主播", text="這句超扯的"),
    TranscriptSegment(start=14.0, end=18.0, speaker="主播", text="我當場笑出來"),
])

PLAN = ClipPlan(
    clip_id="clip1",
    segments=[ClipSegment(start=10.0, end=18.0)],
    clip_type="retention",
    style="funny",
    title="被國小同學搭訕",
    hashtags=["#扯"],
    reason="完整事件弧",
    highlight_words=["超扯"],
    overlay_cues=[
        OverlayCue(t=2.0, kind="sticker", asset="laugh_tears", duration=2.0),
        OverlayCue(t=5.0, kind="effect", asset="vfx-shake", duration=1.5),
    ],
    source_window=CandidateWindow(
        start=0, end=30, score=7.0,
        evidence=[SignalEvidence(signal="chat_velocity", detail="chat 8 則，基線的 8 倍")],
    ),
)


def _clip():
    return plan_to_clip(PLAN, TRANSCRIPT, clip_id="clip1", session_id="sess1")


def test_segments_carry_source_time_and_evidence():
    clip = _clip()
    assert len(clip.segments) == 1
    seg = clip.segments[0]
    assert seg.src_start == 10.0
    assert seg.src_end == 18.0
    assert seg.score == 7.0
    assert "chat" in seg.signal_label.lower() or seg.signal_label  # 訊號標籤有填


def test_program_duration_invariant_holds():
    clip = _clip()
    assert clip.program_duration() == pytest.approx(8.0)


def test_four_tracks_are_produced():
    clip = _clip()
    assert [t.kind for t in clip.tracks] == ["text", "sticker", "vfx", "filter"]


def test_track_order_puts_text_on_top():
    """前端型別註解：tracks[0] 是螢幕最上層。文字必須蓋在最上面。"""
    assert _clip().tracks[0].kind == "text"


def test_title_uses_a_fancy_template():
    clip = _clip()
    text_items = clip.tracks[0].items
    title = text_items[0]
    assert title.text == "被國小同學搭訕"
    assert title.style.template_id == STYLE_TO_TEMPLATE["funny"]
    assert title.y < 30  # 標題在畫面上方


def test_subtitles_are_plain_text_with_highlight_spans():
    clip = _clip()
    subs = clip.tracks[0].items[1:]  # [0] 是標題
    assert [s.text for s in subs] == ["這句超扯的", "我當場笑出來"]
    assert subs[0].style.template_id is None
    assert subs[0].spans[0].length == 2  # 「超扯」
    assert subs[1].spans == []


def test_sticker_cue_becomes_a_sticker_item():
    clip = _clip()
    stickers = clip.tracks[1].items
    assert len(stickers) == 1
    assert stickers[0].asset_id == "laugh_tears"
    assert stickers[0].start == 2.0
    assert stickers[0].end == 4.0  # t + duration


def test_effect_cue_becomes_a_vfx_item():
    clip = _clip()
    vfx = clip.tracks[2].items
    assert len(vfx) == 1
    assert vfx[0].effect_id == "vfx-shake"
    assert vfx[0].start == 5.0
    assert vfx[0].end == 6.5


def test_style_maps_to_a_filter_covering_the_whole_clip():
    clip = _clip()
    filters = clip.tracks[3].items
    assert len(filters) == 1
    assert filters[0].filter_id == STYLE_TO_FILTER["funny"]
    assert filters[0].start == 0.0
    assert filters[0].end == pytest.approx(clip.program_duration())


def test_theme_style_adds_no_filter():
    """theme（知識、觀點）不套濾鏡 —— 自然的畫面比較可信。"""
    plan = PLAN.model_copy(update={"style": "theme"})
    clip = plan_to_clip(plan, TRANSCRIPT, clip_id="c", session_id="s")
    assert clip.tracks[3].items == []


def test_every_referenced_asset_exists_in_the_catalog():
    """產出的 Clip 引用的每一個 id 都必須在 catalog 裡，否則 render 時查不到。"""
    from backend.catalog.filters import load_filters
    from backend.catalog.stickers import load_stickers
    from backend.catalog.templates import load_templates
    from backend.catalog.vfx import load_vfx

    template_ids = {t.id for t in load_templates()}
    filter_ids = {f.id for f in load_filters()}
    sticker_ids = {s.id for s in load_stickers()}
    vfx_ids = {v.id for v in load_vfx()}

    assert set(STYLE_TO_TEMPLATE.values()) <= template_ids
    assert {f for f in STYLE_TO_FILTER.values() if f} <= filter_ids

    clip = _clip()
    for item in clip.tracks[1].items:
        assert item.asset_id in sticker_ids
    for item in clip.tracks[2].items:
        assert item.effect_id in vfx_ids
```

- [ ] **Step 5: 跑測試確認失敗**

Run: `uv run pytest tests/test_to_clip.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 6: 實作 to_clip.py**

```python
# backend/planning/to_clip.py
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
from backend.planning.models import ClipPlan
from backend.planning.subtitles import derive_subtitle_items

# style → 標題用的花字模板（一個 style 一個家族的代表支）
STYLE_TO_TEMPLATE: dict[str, str] = {
    "funny": "baofxiao-01-slam",      # 爆笑大字報·砸落
    "touching": "jinju-01-fade",      # 金句抽暗·淡入
    "music": "ktv-01-wipe",           # KTV逐字·掃色
    "theme": "biaoti-01-namecard",    # 開場標題·名片
    "hype": "retie-01-speedline",     # 熱血賽事·速度線
}

# style → 全片濾鏡。theme（知識、觀點）不套 —— 自然的畫面比較可信。
STYLE_TO_FILTER: dict[str, str | None] = {
    "funny": "color-01-vivid",        # 鮮豔
    "touching": "color-04-jp-fresh",  # 日系清新
    "music": "color-03-cyber-neon",   # 賽博霓虹
    "theme": None,
    "hype": "color-05-hk-rich",       # 港片濃烈
}

TITLE_Y = 15.0  # 標題在畫面上方
TITLE_X = 50.0
TITLE_START = 0.5
TITLE_DURATION = 3.0


def _signal_label(plan: ClipPlan) -> str:
    """把訊號證據濃縮成前端時間軸上顯示的短標籤。"""
    signals = [e.signal for e in plan.source_window.evidence]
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
) -> Clip:
    evidence_detail = (
        plan.source_window.evidence[0].detail if plan.source_window.evidence else ""
    )
    label = _signal_label(plan)

    segments = [
        VideoSegment(
            id=f"seg{i}",
            src_start=s.start,
            src_end=s.end,
            transition_out=("淡入淡出" if i < len(plan.segments) - 1 else None),
            score=plan.source_window.score,
            signal_label=label,
            trig_user="",
            trig_text=evidence_detail,
        )
        for i, s in enumerate(plan.segments)
    ]
    total = program_duration(segments)

    # ── text track：標題（花字）+ 逐句字幕（純文字 + 重點字）
    title = TextItem(
        id="title",
        kind="text",
        start=TITLE_START,
        end=min(TITLE_START + TITLE_DURATION, total),
        text=plan.title,
        x=TITLE_X,
        y=TITLE_Y,
        style=TextStyle(template_id=STYLE_TO_TEMPLATE[plan.style], font_size=72),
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
```

- [ ] **Step 7: 跑測試確認通過**

Run: `uv run pytest tests/test_to_clip.py tests/test_subtitles.py -v`
Expected: 12 + 8 = 20 passed

- [ ] **Step 8: Commit**

```bash
git add backend/planning/to_clip.py backend/planning/subtitles.py tests/test_to_clip.py tests/test_subtitles.py
git commit -m "feat(planning): map ClipPlan onto the multi-track Clip

本 Phase 的核心。Anri 的輸出是一份剪輯腳本，我們的 domain 是多軌時間軸。

關鍵是他的輸出已經內建了跟我們一樣的兩個時間座標系（segments 是來源時間、
overlay_cues.t 是成品時間），所以 mapping 是直接的，不需重算座標。

字幕一律純文字（templateId=None）——有模板時 spans 會失效，而重點字正是
字幕的重點。花字模板只用在標題。"
```

---

### Task 8: Pipeline + 端到端驗證

把整條串起來，用真實的 8 分鐘片段跑出一份真的 `Clip` JSON。

**Files:**
- Create: `backend/pipeline.py`
- Create: `scripts/analyse.py`
- Create: `tests/test_pipeline_e2e.py`

**Interfaces:**
- Produces: `analyse(video: Path, log: Path | None, duration_sec: float, session_id: str, llm=None, asr=None) -> list[Clip]`

- [ ] **Step 1: 實作 pipeline.py**

```python
# backend/pipeline.py
"""分析管線：影片 + log → 多軌 Clip[]。

    ASR ─┬─→ Analyst（內容型選段）─┐
         └─→ SongScout（唱歌偵測）─┤
    log ───→ 反應型訊號 ───────────┴─→ merge_windows → Director → Reviewer
                                                          ↓
                                                   parse_style_plan（規則驗證）
                                                          ↓
                                                   plan_to_clip（多軌 Clip）

反應型訊號實質只有 chat_velocity 一路可靠（設計 §6.2.2），
所以 Analyst 與 SongScout 是主力。
"""
from __future__ import annotations

from pathlib import Path

import traceback
from collections.abc import Sequence

from backend.asr.models import AnnotatedTranscript
from backend.asr.whisper import ASRProvider, FasterWhisperASR
from backend.domain.clip import Clip
from backend.ingest.chat_log import AutoDetectChatLogReader
from backend.ingest.events import AudienceEvent
from backend.llm.agents.analyst import Analyst
from backend.llm.agents.assets import asset_ids
from backend.llm.agents.director import Director
from backend.llm.agents.reviewer import Reviewer
from backend.llm.agents.song_scout import SongScout
from backend.llm.client import GatewayLLM, LLMProvider
from backend.planning.to_clip import plan_to_clip
from backend.signals.merge import merge_windows
from backend.signals.models import CandidateWindow, SingingAnalysis
from backend.signals.reaction import (
    chat_reaction_strength,
    detect_reaction_windows,
    detect_singing_windows,
)


def _singing(
    llm: LLMProvider,
    transcript: AnnotatedTranscript,
    events: Sequence[AudienceEvent],
    duration_sec: float,
) -> list[SingingAnalysis]:
    """LLM 找唱歌區間。例外全程吞下 —— 唱歌是加分訊號，不該讓整條產線掛掉。

    兩件必須做的事（照抄 Anri 的 pipeline，他的註解說明了為什麼）：

    1. **catchy 分數融合**：有 log 時 0.6×LLM 判斷 + 0.4×聊天室反應強度。
    2. **重疊區間合併**：LLM 可能對同一段唱歌吐出多筆微幅不同的區間。不合併的話，
       detect_singing_windows 產出的重疊 window 會在 merge_windows 裡被當成
       「多路不同訊號共振」重複加成，**灌水候選分數**。
    """
    try:
        found = SongScout(llm).scout(transcript)
    except Exception:
        traceback.print_exc()
        return []

    out: list[SingingAnalysis] = []
    for s in found:
        try:
            reaction = chat_reaction_strength(events, duration_sec, s["start"], s["end"])
            catchy = 0.6 * s["catchy"] + 0.4 * reaction if events else s["catchy"]
            out.append(
                SingingAnalysis(
                    start=s["start"], end=s["end"],
                    song=s["song"], artist=s["artist"],
                    confidence=s["confidence"], song_confidence=s["song_confidence"],
                    section=s["section"], catchy_score=round(min(catchy, 1.0), 2),
                    lyric_evidence=s["lyric_evidence"], reason=s["reason"],
                )
            )
        except Exception:
            traceback.print_exc()  # 單筆壞掉不影響同批其他筆
            continue

    out.sort(key=lambda s: s.start)
    merged: list[SingingAnalysis] = []
    for s in out:
        if merged and s.start <= merged[-1].end:
            prev = merged[-1]
            keep = s if (s.confidence, s.end - s.start) > (prev.confidence, prev.end - prev.start) else prev
            merged[-1] = keep.model_copy(update={
                "start": min(prev.start, s.start),
                "end": max(prev.end, s.end),
                "catchy_score": max(prev.catchy_score, s.catchy_score),
            })
        else:
            merged.append(s)
    return merged


def analyse(
    video: Path,
    log: Path | None,
    duration_sec: float,
    session_id: str,
    llm: LLMProvider | None = None,
    asr: ASRProvider | None = None,
    transcript: AnnotatedTranscript | None = None,
) -> list[Clip]:
    llm = llm or GatewayLLM()
    asr = asr or FasterWhisperASR()

    # 1. 逐字稿（可注入，避免重跑 30-60 分鐘的 ASR）
    if transcript is None:
        transcript = asr.transcribe(video)

    # 2. 候選視窗：反應型（log）+ 內容型（LLM）+ 唱歌（LLM）
    events: list[AudienceEvent] = []
    if log is not None:
        events = list(
            AutoDetectChatLogReader()
            .read(log, video_duration_ms=int(duration_sec * 1000))
            .events
        )

    windows: list[CandidateWindow] = []
    windows += detect_reaction_windows(events, duration_sec)
    windows += Analyst(llm).analyze(transcript)
    windows += detect_singing_windows(_singing(llm, transcript, events, duration_sec))
    windows = merge_windows(windows)

    # 3. 導演 → 審片 → 多軌 Clip
    plans = Director(llm).plan(transcript, windows, duration_sec, asset_ids())
    reviewer = Reviewer(llm)

    clips: list[Clip] = []
    for i, plan in enumerate(plans):
        verdict = reviewer.review(plan, transcript)
        if not verdict.passed:
            continue
        clips.append(
            plan_to_clip(plan, transcript, clip_id=f"{session_id}-clip{i}", session_id=session_id)
        )
    return clips
```

**`detect_singing_windows(sings) -> list[CandidateWindow]` 也要一併搬進 `backend/signals/reaction.py`**（Anri 的 `signals.py:110`）：唱歌區間 → 候選視窗，分數 = `5 + catchy_score × 5`（落在 5–10，與其他訊號同量級），並把 `window_start` / `window_end` 填進 evidence —— 那是 `singing_bounds()` 用來硬夾界的依據。

`Director.plan` 的第 4 個參數是素材白名單。Anri 傳的是 `AssetLibrary`；我們沒有那個類別，改傳 `asset_ids()`（Task 5 的 `backend/llm/agents/assets.py`），並在搬 `director.py` 時把它取用 `assets.menu_for_prompt()` 的地方改成 `asset_menu()`。

- [ ] **Step 2: 寫 CLI**

```python
# scripts/analyse.py
"""CLI：影片 + log → Clip JSON。

用法：
    uv run python scripts/analyse.py \
      --video .local/testdata/clip8min.mp4 \
      --log .local/testdata/clip8min_log.csv \
      --out .local/out/clips.json

    # 已經有逐字稿時跳過 ASR（省 30-60 分鐘）
    uv run python scripts/analyse.py --video ... --transcript tests/fixtures/transcript_sample.json
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from backend.asr.models import AnnotatedTranscript
from backend.pipeline import analyse


def _probe_duration(video: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(video)],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", type=Path, required=True)
    ap.add_argument("--log", type=Path)
    ap.add_argument("--transcript", type=Path, help="跳過 ASR，直接用這份逐字稿")
    ap.add_argument("--out", type=Path, default=Path(".local/out/clips.json"))
    ap.add_argument("--session-id", default="sess1")
    args = ap.parse_args()

    duration = _probe_duration(args.video)
    print(f"影片長度：{duration:.1f}s")

    transcript = None
    if args.transcript:
        transcript = AnnotatedTranscript.model_validate_json(
            args.transcript.read_text(encoding="utf-8")
        )
        print(f"用現成逐字稿：{len(transcript.segments)} 句")

    clips = analyse(
        video=args.video, log=args.log, duration_sec=duration,
        session_id=args.session_id, transcript=transcript,
    )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps([c.model_dump(by_alias=True) for c in clips], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n✅ 產出 {len(clips)} 支 clip → {args.out}")
    for c in clips:
        subs = sum(len(t.items) for t in c.tracks if t.kind == "text")
        print(f"  「{c.title}」 {c.program_duration():.1f}s / {len(c.segments)} 段 / {subs} 個文字項目")


if __name__ == "__main__":
    main()
```

- [ ] **Step 3: 寫 e2e 測試（FakeLLM，不打網路）**

```python
# tests/test_pipeline_e2e.py
"""端到端：假的 LLM + 真的逐字稿 → 真的多軌 Clip。

不打網路、不跑 ASR —— 驗的是「串起來會不會斷」，以及產出的 Clip 是否合法。
真的打 gateway 的驗證在 Step 5 手動做。
"""
import json
from pathlib import Path

import pytest

from backend.asr.models import AnnotatedTranscript
from backend.domain.clip import Clip
from backend.llm.client import FakeLLM
from backend.pipeline import analyse

FIXTURE = Path(__file__).parent / "fixtures" / "transcript_sample.json"


@pytest.fixture
def transcript() -> AnnotatedTranscript:
    return AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))


def test_pipeline_produces_a_valid_multitrack_clip(transcript):
    first, last = transcript.segments[0], transcript.segments[-1]
    mid = transcript.segments[len(transcript.segments) // 2]

    # JSON key 必須跟 agent 的 prompt 一致（Analyst 是 "segments"、SongScout 是
    # "singing"、Reviewer 是 passed/issues/notes）——猜錯的話 agent 會拿到空結果，
    # 測試看起來會過但什麼都沒驗到。
    llm = FakeLLM([
        {"segments": []},                                  # Analyst：沒找到內容型候選
        {"singing": []},                                   # SongScout：沒在唱歌
        {                                                  # Director
            "usable": True,
            "segments": [{"start": first.start, "end": mid.end}],
            "clip_type": "retention", "style": "funny",
            "title": "測試標題", "hashtags": ["#test"],
            "reason": "測試", "highlight_words": [first.text[:2]],
            "overlay_cues": [{"t": 1.0, "kind": "sticker",
                              "asset": "laugh_tears", "duration": 2.0}],
        },
        {"passed": True, "issues": [], "notes": "ok"},     # Reviewer
    ])

    clips = analyse(
        video=Path("unused.mp4"), log=None,
        duration_sec=last.end, session_id="sess1",
        llm=llm, transcript=transcript,
    )

    assert len(clips) == 1
    clip = clips[0]

    # 產出的 Clip 必須能通過 domain 的驗證（round-trip）
    Clip.model_validate(json.loads(clip.model_dump_json(by_alias=True)))

    assert clip.program_duration() > 0
    assert [t.kind for t in clip.tracks] == ["text", "sticker", "vfx", "filter"]
    assert clip.tracks[0].items[0].text == "測試標題"          # 標題
    assert len(clip.tracks[0].items) > 1                       # 標題 + 字幕
    assert clip.tracks[1].items[0].asset_id == "laugh_tears"   # 貼圖


def test_rejected_plan_produces_no_clip(transcript):
    """Reviewer 退件 → 不產出 clip。"""
    first = transcript.segments[0]
    mid = transcript.segments[len(transcript.segments) // 2]

    llm = FakeLLM([
        {"segments": []},
        {"singing": []},
        {"usable": True, "segments": [{"start": first.start, "end": mid.end}],
         "clip_type": "retention", "style": "funny", "title": "會被退件",
         "hashtags": [], "reason": "", "highlight_words": [], "overlay_cues": []},
        {"passed": False, "issues": ["有個資風險"], "notes": ""},
    ])

    clips = analyse(video=Path("x.mp4"), log=None, duration_sec=transcript.segments[-1].end,
                    session_id="s", llm=llm, transcript=transcript)
    assert clips == []
```

- [ ] **Step 4: 跑測試**

Run: `uv run pytest tests/test_pipeline_e2e.py -v`
Expected: 2 passed

若 agent 的方法名或 FakeLLM 的回應順序對不上，**改 pipeline 與測試，不要改 agent 的 prompt**。

- [ ] **Step 5: ★ 真的跑一次（真實影片 + 真實 log + 真的 LLM）**

```bash
uv run python scripts/analyse.py \
  --video .local/testdata/clip8min.mp4 \
  --log .local/testdata/clip8min_log.csv \
  --transcript tests/fixtures/transcript_sample.json \
  --out .local/out/clips.json
```

**這是本 Phase 的真正驗收。** 檢查產出的 `clips.json`：

- [ ] 有至少一支 clip
- [ ] `title` 是通順的繁體中文，看得出跟內容有關
- [ ] `segments` 的 `srcStart/srcEnd` 落在影片範圍內，且對齊語句邊界
- [ ] `tracks[0]`（text）有標題 + 一堆字幕，字幕文字跟逐字稿對得起來
- [ ] 字幕的 `spans` 有標到 `highlight_words`
- [ ] `tracks[3]`（filter）的 `filterId` 在 catalog 裡
- [ ] `program_duration` == Σ(srcEnd - srcStart)

**若 LLM 選的段落明顯是垃圾**（例如選到開場問候、或 title 跟內容無關），那是 prompt 與資料的問題，不是程式的問題 —— 記錄下來，不要為了讓它「看起來對」而去改 prompt。

- [ ] **Step 6: Commit**

```bash
git add backend/pipeline.py scripts/analyse.py tests/test_pipeline_e2e.py
git commit -m "feat(pipeline): wire the analysis pipeline end to end

影片 + log → ASR → 訊號 → Analyst/SongScout → Director → Reviewer →
規則驗證 → 多軌 Clip。

e2e 測試用 FakeLLM 不打網路；真的打 gateway 的驗證用 scripts/analyse.py。"
```

---

## 完成後的狀態

Phase 2a 完成時，可以從一支真實直播影片產出**真的、可被前端載入的多軌 Clip JSON**。

**還沒有的（Phase 2b）：** HTTP API（`POST /api/sessions`、`GET /api/sessions/{id}/clips`）、SQLite 儲存、持久化 job queue、上傳與輪詢。

**還沒有的（Phase 3）：** render compiler —— 目前產出的 Clip 還不能變成 mp4。

## 已知的風險與限制

- **反應型訊號只有 chat_velocity 一路可靠**（設計 §6.2.2）。gift 沒資料、笑聲關鍵字幾乎沒訊號。
- **峰值可能集中在開場**（Phase 1 實測 `3654414` 的前 5 名有 4 個落在 4:00–5:00）—— 可能是打招呼潮而非真爆點。跑完 Step 5 要人工核對。
- **ASR 是 CPU 轉錄**，74 分鐘影片約 30–60 分鐘。Phase 2b 的 job queue 必須是持久化的（重啟不能掉）。
- **唱歌偵測認不出歌名**（Anri 實測 0/2）。這是設計上的保守選擇（寧可不猜），不是 bug。
