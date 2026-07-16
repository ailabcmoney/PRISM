# Pipeline v2 Phase A：素材層 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立 v2 統一產線的素材層——ASR 指紋快取＋raw words、P5 留言清洗＋signals.json 持久化、/process 冪等＋選擇性 clear、infra 雙 stack 參數化——現有行為幾乎不變、451 個既有測試維持全綠。

**Architecture:** 全部是「新增持久化產物＋入口防護」：清洗邏輯進 `backend/signals/clean.py`（純函式）、持久化進 `backend/signals/persist.py`（仿 `asr/cache.py` 模式）、process job 接線但 `analyse()` 行為不變（events 改注入）。infra 以 `var.stack` 前綴參數化，預設值下對正式 stack 必須 plan No changes。

**Tech Stack:** Python 3.12 / pydantic v2 / psycopg pool / pytest；Terraform 1.10 + Lightsail；GitHub Actions workflow_dispatch。

## Global Constraints

- 分支 `worktree-pipeline-v2`；**絕不 push main、絕不動 `.github/workflows/deploy.yml`**。
- 既有測試不得變紅：每個 task 結尾跑 `uv run pytest -q` 全套（451 passed, 1 skipped 基線）。
- 設計文件：`docs/superpowers/specs/2026-07-16-pipeline-v2-design.md`；方法論來源 `docs/selection-logic-pack/`。
- 中文註解風格沿用現有 codebase（說明「為什麼」，不說「做什麼」）。
- Storage JSON 落地一律走 tempfile → `storage.put` 模式（見 `backend/asr/cache.py:39-44`）。
- infra 驗收硬閘：`terraform plan`（預設 vars）＝ **No changes**，否則不得 commit。

---

### Task 1: ASR 快取參數指紋 + raw words 落地

**Files:**
- Modify: `backend/asr/models.py`（加 `Word`、`AnnotatedTranscript.words`）
- Modify: `backend/asr/whisper.py`（`Word` 改 import、加 `ASR_FINGERPRINT`、transcribe 帶回 words）
- Modify: `backend/asr/cache.py`（key 含指紋＋legacy fallback、session 副本剝 words）
- Modify: `backend/jobs/process.py:87-92`（傳指紋）
- Test: `tests/test_asr_cache.py`、`tests/test_asr.py`

**Interfaces:**
- Consumes: 現有 `transcript_key/load_cached_transcript/save_transcript`（`backend/asr/cache.py`）。
- Produces: `ASR_FINGERPRINT: str`（whisper.py 模組常數）；`transcript_key(video, fingerprint) -> str`；`load_cached_transcript(storage, video, fingerprint) -> AnnotatedTranscript | None`；`save_transcript(storage, video, transcript, fingerprint) -> None`；`AnnotatedTranscript.words: list[Word] | None`。Phase B 的斷句實驗直接吃快取裡的 words。

- [ ] **Step 1: 寫失敗測試（tests/test_asr_cache.py 追加）**

```python
from backend.asr.models import AnnotatedTranscript, TranscriptSegment, Word
from backend.asr.cache import (
    load_cached_transcript, load_session_transcript,
    save_session_transcript, save_transcript, transcript_key,
)

FP = "medium-int8-beam5-vad-zh-punct1"


def _t(words=None):
    return AnnotatedTranscript(
        segments=[TranscriptSegment(start=0.0, end=1.0, speaker="主播", text="哈囉")],
        words=words,
    )


def test_transcript_key_contains_fingerprint(tmp_path):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"abc")
    key = transcript_key(video, FP)
    assert key.startswith("transcripts/") and key.endswith(f"-{FP}.json")


def test_load_falls_back_to_legacy_key(storage, tmp_path):
    # 舊資料（無指紋 key）要能被讀到：正式站既有快取都是這一版參數產的。
    video = tmp_path / "v.mp4"
    video.write_bytes(b"abc")
    save_transcript(storage, video, _t(), fingerprint=None)  # 寫 legacy key
    assert load_cached_transcript(storage, video, FP) is not None


def test_words_roundtrip_in_content_cache(storage, tmp_path):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"abc")
    save_transcript(storage, video, _t(words=[Word(word="哈囉", start=0.0, end=1.0)]), FP)
    got = load_cached_transcript(storage, video, FP)
    assert got.words and got.words[0].word == "哈囉"


def test_session_copy_strips_words(storage):
    save_session_transcript(storage, "s1", _t(words=[Word(word="哈囉", start=0.0, end=1.0)]))
    assert load_session_transcript(storage, "s1").words is None
```

（`storage` fixture 沿用 `tests/conftest.py` 既有者；若名稱不同，抄該檔其他測試的寫法。）

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_asr_cache.py -q`
Expected: FAIL — `ImportError: cannot import name 'Word' from 'backend.asr.models'`

- [ ] **Step 3: 實作**

`backend/asr/models.py` 追加（`TranscriptSegment` 之上）：

```python
class Word(BaseModel):
    """詞級時間戳。留存 raw words 讓斷句常數可以離線重調，不必重付 ASR。"""

    word: str
    start: float
    end: float
```

`AnnotatedTranscript` 加欄位：

```python
class AnnotatedTranscript(BaseModel):
    segments: list[TranscriptSegment]
    # 內容快取才帶（session 副本剝掉：transcript 端點不需要、payload 省 10 倍）
    words: list[Word] | None = None
```

`backend/asr/whisper.py`：刪掉本地 `@dataclass Word`（whisper.py:27-31），改
`from backend.asr.models import AnnotatedTranscript, TranscriptSegment, Word`；
在常數區（`TRIM_TRAILING` 之後）加：

```python
# ASR 參數指紋：進快取 key。改任何轉錄/斷句參數時 bump 尾碼，
# 否則舊快取靜默命中、新參數永遠不生效（正式站已因 small→medium 混版一次）。
ASR_FINGERPRINT = "medium-int8-beam5-vad-zh-punct1"
```

transcribe 回傳改：`return AnnotatedTranscript(segments=split_by_punctuation(words), words=words)`

`backend/asr/cache.py`：

```python
def transcript_key(video: Path, fingerprint: str | None) -> str:
    sha = _sha256(video)
    if fingerprint is None:  # legacy：指紋制之前寫入的 key
        return f"transcripts/{sha}.json"
    return f"transcripts/{sha}-{fingerprint}.json"


def load_cached_transcript(
    storage: Storage, video: Path, fingerprint: str
) -> AnnotatedTranscript | None:
    # 先指紋 key；miss 再讀 legacy——正式站既有快取即當前參數產物，直接沿用
    for key in (transcript_key(video, fingerprint), transcript_key(video, None)):
        if storage.exists(key):
            with storage.materialize(key) as path:
                return AnnotatedTranscript.model_validate_json(path.read_text(encoding="utf-8"))
    return None


def save_transcript(
    storage: Storage, video: Path, transcript: AnnotatedTranscript, fingerprint: str | None
) -> None:
    key = transcript_key(video, fingerprint)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "transcript.json"
        tmp.write_text(transcript.model_dump_json(indent=2), encoding="utf-8")
        storage.put(key, tmp)
```

`save_session_transcript` 第一行前加剝 words：

```python
    transcript = transcript.model_copy(update={"words": None})
```

`backend/jobs/process.py`：import 加 `from backend.asr.whisper import ASR_FINGERPRINT`（併入既有 whisper import 行），呼叫改
`load_cached_transcript(storage, video, ASR_FINGERPRINT)` 與
`save_transcript(storage, video, transcript, ASR_FINGERPRINT)`。

順手把 whisper.py:83 說謊的 docstring 改為：`"""本機 CPU 轉錄。medium / int8 / beam5 —— 中文同音字錯誤率明顯低於 small/greedy。"""`

- [ ] **Step 4: 跑測試確認通過＋全套回歸**

Run: `uv run pytest tests/test_asr_cache.py tests/test_asr.py -q && uv run pytest -q`
Expected: 新測試 PASS；全套 455+ passed（其他呼叫 `save_transcript` 的既有測試若炸簽名，同步補上 fingerprint 參數）。

- [ ] **Step 5: Commit**

```bash
git add backend/asr tests/test_asr_cache.py tests/test_asr.py backend/jobs/process.py
git commit -m "feat(asr): 快取 key 加參數指紋、raw words 落地——調參不再被舊快取靜默吞掉"
```

---

### Task 2: P5 留言清洗模組（規則版）

**Files:**
- Create: `backend/signals/clean.py`
- Test: `tests/test_signals_clean.py`

**Interfaces:**
- Consumes: `AudienceEvent/AudienceEventKind`（`backend/ingest/events.py`）、`AnnotatedTranscript`。
- Produces: `CleanSignals`（pydantic model，signals.json 的 schema）；`clean_events(events, duration_sec) -> CleanSignals`；`detect_host_reads(signals, transcript) -> list[HostRead]`；`collect_proper_nouns(chats) -> list[ProperNoun]`。Phase B 的切角 prompt 直接吃這個 model。

- [ ] **Step 1: 寫失敗測試（tests/test_signals_clean.py 新檔）**

```python
from backend.asr.models import AnnotatedTranscript, TranscriptSegment
from backend.ingest.events import AudienceEvent, AudienceEventKind
from backend.signals.clean import (
    clean_events, collect_proper_nouns, detect_host_reads, is_spam,
)


def _chat(i, at_s, text, user="u"):
    return AudienceEvent(
        event_id=f"e{i}", at_ms=int(at_s * 1000),
        kind=AudienceEventKind.CHAT, author=user, text=text,
    )


def test_spam_patterns_filtered():
    assert is_spam("輸入浪浪ID 123 搜尋我")
    assert is_spam("送他專屬禮物衝榜前十")
    assert is_spam("主播晚上好")
    assert not is_spam("棗泥吃棗泥也太好笑")


def test_numeric_hype_is_separate_signal():
    events = [_chat(0, 10.0, "666666"), _chat(1, 11.0, "88888"), _chat(2, 12.0, "超好笑")]
    s = clean_events(events, duration_sec=60.0)
    assert [c.text for c in s.chats] == ["超好笑"]      # 純數字不算聊天
    assert s.hype == [10.0, 11.0]                        # 但保留為氣氛訊號


def test_spikes_use_clean_chats_only():
    # 30 則 spam 灌在 t=30s bucket，3 則真聊天在 t=90s bucket
    events = [_chat(i, 30.0 + i * 0.1, "輸入浪浪ID 追起來") for i in range(30)]
    events += [_chat(100 + i, 90.0 + i, f"真的很好笑{i}") for i in range(3)]
    s = clean_events(events, duration_sec=120.0)
    assert all(sp.t_bucket != 30.0 for sp in s.spikes)   # spam bucket 不得成峰
    assert s.spam_ratio > 0.8


def test_host_read_detected_within_window():
    transcript = AnnotatedTranscript(segments=[
        TranscriptSegment(start=50.0, end=53.0, speaker="主播", text="有人說想聽破音是不是"),
    ])
    events = [_chat(0, 20.0, "想聽破音", user="魚兒")]
    s = clean_events(events, duration_sec=100.0)
    reads = detect_host_reads(s, transcript)
    assert len(reads) == 1 and reads[0].t == 50.0 and reads[0].user == "魚兒"


def test_proper_nouns_need_repeats_from_multiple_users():
    events = [_chat(i, float(i), "棗泥", user=f"u{i % 3}") for i in range(4)]
    events += [_chat(99, 50.0, "只出現一次的詞")]
    nouns = collect_proper_nouns(clean_events(events, 60.0).chats)
    assert nouns and nouns[0].name == "棗泥" and nouns[0].count == 4
    assert all(n.name != "只出現一次的詞" for n in nouns)
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_signals_clean.py -q`
Expected: FAIL — `ModuleNotFoundError: backend.signals.clean`

- [ ] **Step 3: 實作 `backend/signals/clean.py`（完整檔案）**

```python
"""P5 留言訊號清洗（規則版）。log → 乾淨觀眾訊號，落地成 sessions/{id}/signals.json。

規則抄自 docs/selection-logic-pack/02_prompts/prompt_05_留言訊號.md：
實測真實聊天只佔全部 log 事件 ~7%，spam 不先過濾，密度尖峰就是抽獎與宣傳模板。
黃金訊號是「主持人讀留言」——留言先出現、主播稍後唸出來，天生雙向互動高光。
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence
from statistics import median

from pydantic import BaseModel

from backend.asr.models import AnnotatedTranscript
from backend.ingest.events import AudienceEvent, AudienceEventKind

SPAM_PATTERNS = [
    re.compile(r"輸入浪.{0,4}ID"),
    re.compile(r"搜尋.{0,8}ID"),
    re.compile(r"送.{0,6}專屬禮物"),
    re.compile(r"拍立得"),
    re.compile(r"榜前"),
    re.compile(r"^主播(早安?|午安|中午好|晚上好|晚安)"),
]
HYPE_RE = re.compile(r"^(?:[0-9]{3,}|6{3,}|8{3,}|7{3,})$")
SPIKE_BUCKET_SEC = 30.0
SPIKE_TOP_N = 10
HOST_READ_MIN_CHARS = 4       # 太短的留言（「哈哈」）子字串比對全是誤命中
HOST_READ_WINDOW_SEC = 90.0   # 留言出現後多久內被唸出來才算「讀留言」
PROPER_NOUN_MIN_COUNT = 3
PROPER_NOUN_MIN_USERS = 2
_NON_WORD = re.compile(r"[\s\W]+", re.UNICODE)


class CleanChat(BaseModel):
    t: float
    user: str
    text: str


class Spike(BaseModel):
    t_bucket: float
    count: int


class HostRead(BaseModel):
    t: float            # 主播唸出來的時刻（transcript segment start）
    user: str
    text: str           # 原留言
    matched_text: str   # 命中的逐字稿句子


class ProperNoun(BaseModel):
    name: str
    count: int


class CleanSignals(BaseModel):
    chats: list[CleanChat]
    spam_ratio: float
    spikes: list[Spike]
    hype: list[float]
    join_surges: list[float]
    host_reads: list[HostRead] = []
    proper_nouns: list[ProperNoun] = []
    content_type: str | None = None  # Phase B 由唱歌區間填：表演型/綜藝型/混合


def is_spam(text: str) -> bool:
    return any(p.search(text) for p in SPAM_PATTERNS)


def _norm(text: str) -> str:
    return _NON_WORD.sub("", text)


def clean_events(events: Sequence[AudienceEvent], duration_sec: float) -> CleanSignals:
    chats: list[CleanChat] = []
    hype: list[float] = []
    spam = 0
    total = 0
    for e in events:
        if e.kind is not AudienceEventKind.CHAT or not e.text:
            continue
        t = e.at_ms / 1000.0
        if not 0 <= t <= duration_sec:
            continue
        total += 1
        text = e.text.strip()
        if HYPE_RE.match(_norm(text)):
            hype.append(t)  # 純數字彈幕：氣氛訊號，不算聊天
            continue
        if is_spam(text):
            spam += 1
            continue
        chats.append(CleanChat(t=t, user=e.author or "", text=text))

    n = max(1, math.ceil(duration_sec / SPIKE_BUCKET_SEC))
    counts = [0] * n
    for c in chats:
        counts[min(int(c.t // SPIKE_BUCKET_SEC), n - 1)] += 1
    top = sorted(
        (Spike(t_bucket=i * SPIKE_BUCKET_SEC, count=c) for i, c in enumerate(counts) if c > 0),
        key=lambda s: s.count, reverse=True,
    )[:SPIKE_TOP_N]

    return CleanSignals(
        chats=chats,
        spam_ratio=round(spam / total, 3) if total else 0.0,
        spikes=sorted(top, key=lambda s: s.t_bucket),
        hype=hype,
        join_surges=_join_surges(events, duration_sec),
    )


def _join_surges(events: Sequence[AudienceEvent], duration_sec: float) -> list[float]:
    """進房速率突增。Lang Live CSV 只匯出 chat，這路通常是空的——JSON log 才有。"""
    joins = [e.at_ms / 1000.0 for e in events if e.kind is AudienceEventKind.VIEWERS]
    if len(joins) < 10:
        return []
    n = max(1, math.ceil(duration_sec / 60.0))
    counts = [0] * n
    for t in joins:
        if 0 <= t <= duration_sec:
            counts[min(int(t // 60.0), n - 1)] += 1
    base = max(median(counts), 1.0)
    return [i * 60.0 for i, c in enumerate(counts) if c / base >= 3.0 and c >= 5]


def detect_host_reads(signals: CleanSignals, transcript: AnnotatedTranscript) -> list[HostRead]:
    reads: list[HostRead] = []
    for chat in signals.chats:
        needle = _norm(chat.text)
        if len(needle) < HOST_READ_MIN_CHARS:
            continue
        for seg in transcript.segments:
            if seg.start < chat.t:
                continue  # 只找留言「之後」被唸出來的（讀留言的因果方向）
            if seg.start > chat.t + HOST_READ_WINDOW_SEC:
                break
            if needle in _norm(seg.text):
                reads.append(HostRead(
                    t=seg.start, user=chat.user, text=chat.text, matched_text=seg.text,
                ))
                break
    return reads


def collect_proper_nouns(chats: Sequence[CleanChat]) -> list[ProperNoun]:
    """專名候選（規則版）：同一短訊息被 ≥2 人重複 ≥3 次。粗糙但零成本；
    精準版靠 Phase B 切角 prompt 的 asr_fixes 欄位（LLM 對照留言拼法回報）。"""
    counter: Counter[str] = Counter()
    users: dict[str, set[str]] = {}
    for c in chats:
        key = _norm(c.text)
        if 2 <= len(key) <= 6:
            counter[key] += 1
            users.setdefault(key, set()).add(c.user)
    return [
        ProperNoun(name=k, count=v)
        for k, v in counter.most_common(20)
        if v >= PROPER_NOUN_MIN_COUNT and len(users[k]) >= PROPER_NOUN_MIN_USERS
    ]
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_signals_clean.py -q`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add backend/signals/clean.py tests/test_signals_clean.py
git commit -m "feat(signals): P5 留言清洗規則版——spam 過濾、乾淨尖峰、讀留言偵測、專名候選"
```

---

### Task 3: signals.json 持久化 + process 接線 + analyse 注入 events

**Files:**
- Create: `backend/signals/persist.py`
- Modify: `backend/jobs/process.py`（parse 一次 events → 清洗 → 落地 → 注入 analyse）
- Modify: `backend/pipeline.py:108-131`（`analyse` 加 `events` 參數）
- Test: `tests/test_signals_clean.py`（persist round-trip）、`tests/test_process_job.py`（signals.json 產出）

**Interfaces:**
- Consumes: Task 2 的 `CleanSignals/clean_events/detect_host_reads/collect_proper_nouns`；`Storage.put/exists/materialize`。
- Produces: `signals_key(session_id) -> str`（`sessions/{id}/signals.json`）；`save_signals(storage, session_id, signals)`；`load_signals(storage, session_id) -> CleanSignals | None`；`analyse(..., events: Sequence[AudienceEvent] | None = None)`。Phase B 的切角層與 angle 路徑改吃 `load_signals`。

- [ ] **Step 1: 寫失敗測試**

`tests/test_signals_clean.py` 追加：

```python
from backend.signals.persist import load_signals, save_signals, signals_key


def test_signals_persist_roundtrip(storage):
    s = clean_events([_chat(0, 10.0, "真的好笑")], duration_sec=60.0)
    save_signals(storage, "s1", s)
    got = load_signals(storage, "s1")
    assert got is not None and got.chats[0].text == "真的好笑"
    assert signals_key("s1") == "sessions/s1/signals.json"
```

`tests/test_process_job.py` 追加（fixture 沿用該檔既有的 fake storage/repo/llm 寫法）：

```python
def test_process_writes_signals_json(...existing fixtures...):
    # 跑一次 process job（帶 log 的 session）後：
    assert storage.exists("sessions/{session_id}/signals.json")
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_signals_clean.py tests/test_process_job.py -q
Expected: FAIL — `ModuleNotFoundError: backend.signals.persist`

- [ ] **Step 3: 實作**

`backend/signals/persist.py`（完整檔案，仿 `asr/cache.py`）：

```python
"""signals.json 落地。log 上傳後不可變 ⇒ 清洗結果可永久重用（angle/suggest 免重算）。"""

from __future__ import annotations

from pathlib import Path
import tempfile

from backend.signals.clean import CleanSignals
from backend.store.blobs import Storage


def signals_key(session_id: str) -> str:
    return f"sessions/{session_id}/signals.json"


def save_signals(storage: Storage, session_id: str, signals: CleanSignals) -> None:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "signals.json"
        tmp.write_text(signals.model_dump_json(indent=2), encoding="utf-8")
        storage.put(signals_key(session_id), tmp)


def load_signals(storage: Storage, session_id: str) -> CleanSignals | None:
    key = signals_key(session_id)
    if not storage.exists(key):
        return None
    with storage.materialize(key) as path:
        return CleanSignals.model_validate_json(path.read_text(encoding="utf-8"))
```

`backend/pipeline.py` `analyse` 簽名加 `events: Sequence[AudienceEvent] | None = None`；
把 pipeline.py:126-131 的 log 解析改成：

```python
    if events is None:
        events = []
        if log is not None:
            events = list(
                AutoDetectChatLogReader()
                .read(str(log), video_duration_ms=int(duration_sec * 1000))
                .events
            )
```

`backend/jobs/process.py`：在「2. 分析」之前（`with log_cm as log:` 內）插入：

```python
                # 1.7 留言清洗一次，落地 signals.json（angle/suggest 之後直接重用，
                # 不再每個 job 重 parse 整份 log）。清洗失敗不擋產線。
                events: list[AudienceEvent] = []
                if log is not None:
                    try:
                        events = list(
                            AutoDetectChatLogReader()
                            .read(str(log), video_duration_ms=int(session.duration_sec * 1000))
                            .events
                        )
                    except Exception as exc:  # noqa: BLE001
                        place_warnings.append(f"log 解析失敗，反應訊號停用：{exc}")
                try:
                    signals = clean_events(events, session.duration_sec)
                    signals = signals.model_copy(update={
                        "host_reads": detect_host_reads(signals, transcript),
                        "proper_nouns": collect_proper_nouns(signals.chats),
                    })
                    save_signals(storage, session.id, signals)
                except Exception as exc:  # noqa: BLE001
                    place_warnings.append(f"訊號清洗失敗：{type(exc).__name__}: {exc}")
```

analyse 呼叫加 `events=events`（log 參數保留，向後相容）。新增 import：

```python
from backend.ingest.chat_log import AutoDetectChatLogReader
from backend.ingest.events import AudienceEvent
from backend.signals.clean import clean_events, collect_proper_nouns, detect_host_reads
from backend.signals.persist import save_signals
```

- [ ] **Step 4: 跑測試確認通過＋全套回歸**

Run: `uv run pytest tests/test_signals_clean.py tests/test_process_job.py -q && uv run pytest -q`
Expected: 全綠（analyse 簽名是加參數不是改參數，既有呼叫端不受影響）。

- [ ] **Step 5: Commit**

```bash
git add backend/signals/persist.py backend/pipeline.py backend/jobs/process.py tests/
git commit -m "feat(signals): signals.json 持久化——process 清洗一次、全站重用；analyse 支援注入 events"
```

---

### Task 4: /process 冪等 + 選擇性 clear_clips

**Files:**
- Modify: `backend/store/repo.py`（加 `active_job`、`clear_generated_clips`）
- Modify: `backend/api/routes/sessions.py:111-121`（start_process 去重）
- Modify: `backend/jobs/process.py:121-126`（改用選擇性 clear、highlight_count 算總數）
- Test: `tests/test_store_repo.py`、`tests/test_api_sessions.py`、`tests/test_process_job.py`

**Interfaces:**
- Consumes: clips 表既有 `created_at/updated_at`（`update_clip` 會刷 updated_at＝「被編輯過」的天然標記，`backend/store/repo.py:224-230`）；process 片 id 型如 `{session}-clip{i}`、angle 片 `{session}-angle-{uuid}`（`backend/jobs/angle.py`）。
- Produces: `Repo.active_job(session_id, kind) -> Job | None`；`Repo.clear_generated_clips(session_id) -> int`。

- [ ] **Step 1: 寫失敗測試**

`tests/test_store_repo.py` 追加：

```python
def test_clear_generated_clips_preserves_angle_and_edited(repo):
    # 三支片：process 原生、angle 片、被編輯過的 process 片
    repo.save_clip("s1-clip0", "s1", "{}")
    repo.save_clip("s1-angle-abc123", "s1", "{}")
    repo.save_clip("s1-clip1", "s1", "{}")
    repo.update_clip("s1-clip1", "{}")          # 編輯 → updated_at > created_at
    removed = repo.clear_generated_clips("s1")
    ids = {c.get("id") for c in repo.get_clips("s1")}  # 依 conftest 的 clip JSON 形狀調整
    assert removed == 1                          # 只清了 s1-clip0
    assert repo.get_clip("s1-angle-abc123") is not None
    assert repo.get_clip("s1-clip1") is not None


def test_active_job_returns_queued_process(repo):
    repo.create_job("j1", "s1", "process")
    job = repo.active_job("s1", "process")
    assert job is not None and job.id == "j1"
    assert repo.active_job("s1", "render") is None
```

`tests/test_api_sessions.py` 追加：

```python
def test_start_process_is_idempotent_while_active(client, ...):
    r1 = client.post(f"/api/sessions/{sid}/process")
    r2 = client.post(f"/api/sessions/{sid}/process")
    assert r1.status_code == r2.status_code == 202
    assert r1.json()["jobId"] == r2.json()["jobId"]   # 排隊中重打不會疊第二支 job
```

（save_clip 需要合法 session 外鍵；沿用各測試檔既有的建 session helper。）

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_store_repo.py tests/test_api_sessions.py -q`
Expected: FAIL — `AttributeError: 'Repo' object has no attribute 'clear_generated_clips'`

- [ ] **Step 3: 實作**

`backend/store/repo.py`（`clear_clips` 之後加）：

```python
    def clear_generated_clips(self, session_id: str) -> int:
        """process 重跑前清舊——只清「process 產生且從沒被編輯過」的片。

        angle 片（id 含 -angle-）與編輯過的片（updated_at > created_at，
        update_clip 會刷新）是使用者資產，重跑分析不得摧毀。"""
        with self.pool.connection() as conn:
            cur = conn.execute(
                "DELETE FROM clips WHERE session_id=%s AND id LIKE %s"
                " AND updated_at = created_at",
                (session_id, f"{session_id}-clip%"),
            )
            return cur.rowcount
```

（`active_angle_jobs` 之後加）：

```python
    def active_job(self, session_id: str, kind: str) -> Job | None:
        """該場還在排隊/執行中的指定 kind job——/process 冪等去重用。"""
        with self.pool.connection() as conn:
            row = conn.execute(
                "SELECT * FROM jobs WHERE session_id=%s AND kind=%s"
                " AND status IN ('queued','running') ORDER BY created_at DESC LIMIT 1",
                (session_id, kind),
            ).fetchone()
        return self._job(row) if row else None
```

`backend/api/routes/sessions.py` `start_process`：

```python
    if repo.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    # 冪等：排隊/執行中就回同一支 job。重打 /process 不得疊 job——
    # 疊了會重跑整條產線並清掉既有片。
    existing = repo.active_job(session_id, "process")
    if existing is not None:
        return {"jobId": existing.id}
    job_id = uuid.uuid4().hex
    repo.create_job(job_id, session_id, "process")
    return {"jobId": job_id}
```

`backend/jobs/process.py` 落 DB 段改：

```python
        repo.set_job_progress(job.id, 0.9, "寫入結果")
        repo.clear_generated_clips(session.id)
        for clip in clips:
            repo.save_clip(clip.id, session.id, clip.model_dump_json(by_alias=True))
        repo.set_session_counts(
            session.id, highlight_count=len(repo.get_clips(session.id))
        )
```

- [ ] **Step 4: 跑測試確認通過＋全套回歸**

Run: `uv run pytest tests/test_store_repo.py tests/test_api_sessions.py tests/test_process_job.py -q && uv run pytest -q`
Expected: 全綠。若 `test_process_job` 有「重跑清空全部」的既有斷言，改成斷言新行為（angle/編輯片保留）——那是這個 task 的規格變更，在 commit message 說明。

- [ ] **Step 5: Commit**

```bash
git add backend/store/repo.py backend/api/routes/sessions.py backend/jobs/process.py tests/
git commit -m "feat(jobs): /process 冪等＋重跑只清未編輯的 process 片——切角片與人工精修不再被摧毀"
```

---

### Task 5: infra 雙 stack 參數化 + deploy-v2 workflow + seed 腳本

**Files:**
- Modify: `infra/app/variables.tf`、`compute.tf`、`database.tf`、`frontend.tf`、`storage.tf`、`iam.tf`、`logging.tf`
- Create: `.github/workflows/deploy-v2.yml`
- Create: `scripts/deploy/seed_v2_from_prod.sh`

**Interfaces:**
- Consumes: 現有 tf 資源（名稱全部 `prism-` 硬編碼）；tfstate `s3://prism-tfstate-519286399668/app/terraform.tfstate`。
- Produces: `var.stack`（預設 `"prism"`）；v2 stack 用 `-backend-config="key=v2/terraform.tfstate"` ＋ `-var stack=prism-v2`。**main 的 `deploy.yml` 一個字不動。**

- [ ] **Step 1: 參數化資源名**

`variables.tf` 加：

```hcl
# 平行 stack 前綴：預設 "prism"＝正式 stack（plan 必須 No changes）；
# v2 試車 stack 用 -var stack=prism-v2 + 獨立 tfstate key。
variable "stack" { default = "prism" }
```

逐檔把硬編碼名稱換成前綴插值（值不變是驗收條件）：

- `compute.tf`：`"prism-key"` → `"${var.stack}-key"`、`"prism-backend"` → `"${var.stack}-backend"`、`"prism-ip"` → `"${var.stack}-ip"`、`"prism-lb"` → `"${var.stack}-lb"`
- `database.tf`：`relational_database_name = "prism-db"` → `"${var.stack}-db"`（`master_database_name`/`master_username` 維持 `"prism"`——DB 內部名不跨 instance 衝突）
- `frontend.tf`：`bucket = "prism-site-${var.account_id}"` → `"${var.stack}-site-${var.account_id}"`
- `storage.tf`：`bucket = "prism-data-${var.account_id}"` → `"${var.stack}-data-${var.account_id}"`
- `iam.tf`：`"prism-s3-reader"` → `"${var.stack}-s3-reader"`
- `logging.tf`：`"prism-logs-writer"` → `"${var.stack}-logs-writer"`；CloudWatch log group 名同樣加前綴

- [ ] **Step 2: 驗證正式 stack 零變更（硬閘）**

```bash
cd infra/app
eval "$(grep '^export AWS' ~/.zshrc)"   # sandbox creds（過期就重新登入，見 memory）
terraform init
terraform plan
```

Expected: `No changes. Your infrastructure matches the configuration.`
掃殘留：`grep -rn '"prism-' infra/app/*.tf` 只剩 `variable "stack"` 的預設值與 tfstate backend bucket。
**plan 有任何 diff → 修到 No changes 才准進 Step 3。**

- [ ] **Step 3: 建 `.github/workflows/deploy-v2.yml`**

複製 `deploy.yml` 後改四處（其餘逐行相同）：

```yaml
name: deploy-v2

on:
  workflow_dispatch: {}        # 只手動：gh workflow run deploy-v2.yml --ref worktree-pipeline-v2

concurrency:
  group: prism-v2-deploy       # 與正式 deploy 的 group 分開，互不排隊
  cancel-in-progress: false
```

Terraform 兩步改成：

```yaml
      - name: Terraform apply (infra/app, v2 stack)
        working-directory: infra/app
        run: |
          terraform init -backend-config="key=v2/terraform.tfstate"
          terraform apply -auto-approve -var stack=prism-v2
```

（Capture outputs／Ship backend／Build & deploy frontend 三步照抄——outputs 會自然指到 v2 的 instance/bucket/CF。）

- [ ] **Step 4: 建 `scripts/deploy/seed_v2_from_prod.sh`**

```bash
#!/usr/bin/env bash
# 把正式站的測試 session（影片+log+逐字稿快取）搬進 v2 stack：
#   ./seed_v2_from_prod.sh <V2_API_BASE> <SESSION_ID> [SESSION_ID...]
# 逐字稿快取整包同步（內容定址、兩邊參數相同），省掉 30-60 分鐘 ASR 重跑。
set -euo pipefail
PROD_BUCKET=prism-data-519286399668
V2_BUCKET=prism-v2-data-519286399668
API="$1"; shift

aws s3 sync "s3://$PROD_BUCKET/transcripts/" "s3://$V2_BUCKET/transcripts/"

for SID in "$@"; do
  TD=$(mktemp -d)
  aws s3 cp "s3://$PROD_BUCKET/sessions/$SID/source.mp4" "$TD/source.mp4"
  aws s3 cp "s3://$PROD_BUCKET/sessions/$SID/log.csv" "$TD/log.csv" || true
  ARGS=(-F "video=@$TD/source.mp4;type=video/mp4" \
        -F "streamerId=seed" -F "streamerName=試車" -F "title=v2-seed-$SID")
  [ -f "$TD/log.csv" ] && ARGS+=(-F "log=@$TD/log.csv;type=text/csv")
  NEW_ID=$(curl -sS -X POST "$API/api/sessions" "${ARGS[@]}" | python3 -c 'import json,sys;print(json.load(sys.stdin)["sessionId"])')
  curl -sS -X POST "$API/api/sessions/$NEW_ID/process"
  echo "seeded $SID -> $NEW_ID"
  rm -rf "$TD"
done
```

`chmod +x scripts/deploy/seed_v2_from_prod.sh`

- [ ] **Step 5: Commit**

```bash
git add infra/app .github/workflows/deploy-v2.yml scripts/deploy/seed_v2_from_prod.sh
git commit -m "infra: stack 前綴參數化＋deploy-v2 手動部署線——v2 試車與正式環境完全隔離"
```

（實際開 v2 stack 等 Phase B 完成、第一次試車前再 dispatch——A 階段只準備好機制。）

---

## Self-Review 紀錄

- 規格覆蓋：設計文件 Phase A 四項 → Task 1（指紋+words）、Task 2+3（P5+signals.json）、Task 4（冪等+clear）、Task 5（infra）。內容類型判定依設計文件移至 Phase B（輸入是唱歌區間，A 的舊管線拿不到）。
- 型別一致：`CleanSignals` 在 Task 2 定義、Task 3 persist/process 沿用同名；`ASR_FINGERPRINT` 在 Task 1 定義、process 直接 import；`active_job/clear_generated_clips` 簽名前後一致。
- 已知留白（刻意）：conftest fixture 名稱以現檔為準（測試碼註明）；`test_process_job` 的既有 fake 結構沿用該檔慣例——這兩處是「照抄鄰居」而非發明新設計。
