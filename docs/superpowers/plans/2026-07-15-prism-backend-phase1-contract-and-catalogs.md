# PRISM 後端重做 Phase 1：契約與素材目錄 — 實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 讓前端能打 `GET /api/catalogs` 拿到四個真實素材目錄（花字模板 100 支、濾鏡 58 支、畫面特效 7 支、貼圖 12 支，全部含縮圖 URL），把剪輯台上的灰色方塊換成真圖。

**Architecture:** 刪除舊 `backend/`（保留 `chat_log.py`），以 FastAPI + Pydantic 重建。Domain 直接對齊前端 `web/src/types/index.ts` 的 `Clip` 多軌模型。Catalog 由 vendor 進來的 Clark／Anri 素材建構，所有路徑經 `config` 注入，不得 cwd-relative。

**Tech Stack:** Python 3.12、uv、FastAPI、Pydantic v2、pytest、ffmpeg（含 libass/libfreetype）、Node + npx（花字模板縮圖）

**設計文件：** `docs/superpowers/specs/2026-07-15-prism-backend-rebuild-design.md`

## Global Constraints

- **Python 3.12**。不可用 3.14（`faster-whisper` / `ctranslate2` 的 wheel 支援未驗證）。
- **ffmpeg 必須含 libass 與 libfreetype**。Homebrew core 版兩者皆無，需 `brew install homebrew-ffmpeg/ffmpeg/ffmpeg`。驗證：`ffmpeg -filters | grep drawtext` 必須有輸出。
- **所有素材與 catalog 路徑一律經 `backend/config.py` 注入**。禁止任何 cwd-relative 的 `Path("assets/...")` —— Clark 與 Anri 都栽在這裡。
- **前端型別是契約基準。後端不得要求前端修改任何一行。** 後端能力不足時只能「不提供該項目」或「降級並回 warning」。
- **API 的 JSON 一律 camelCase**（對齊前端 TS）。Pydantic 用 `alias_generator=to_camel` + `populate_by_name=True`。
- **時間單位一律是秒（float）**，與前端一致。（舊 backend 用 int milliseconds，不要沿用。）
- **不搬 BGM**。Anri 的 4 首是 Kevin MacLeod CC BY 4.0（非 CC0），對外發布需署名，本版不做。
- 貼圖為 OpenMoji（CC BY-SA 4.0）、字型為 jf-openhuninn（OFL 1.1），`source` 欄位必須保留。

## File Structure

```
backend/
  __init__.py
  config.py                 Settings：assets 根目錄、data 目錄（唯一的路徑真相）
  ingest/
    __init__.py
    events.py               AudienceEvent / AudienceEventKind / ChatLogReadResult
    chat_log.py             Lang Live Kibana CSV parser（從舊 backend 保留）
  domain/
    __init__.py
    timeline.py             source ↔ program 時間換算（純函式）
    clip.py                 Clip / VideoSegment / Track / TrackItem（Pydantic）
  catalog/
    __init__.py
    models.py               TextTemplate / FilterAsset / StickerAsset / VfxAsset
    vf_to_css.py            ffmpeg vf → CSS filter（移植 Clark 的 vfToCss）
    filters.py              Clark filter_catalog → 58 支 FilterAsset
    templates.py            Clark fx_catalog → 100 支 TextTemplate
    stickers.py             Anri assets → 12 支 StickerAsset
    vfx.py                  7 支畫面特效（vf template + intensity 參數化）
    registry.py             統一載入與查詢
  api/
    __init__.py
    app.py                  FastAPI app factory
    routes/
      __init__.py
      catalogs.py           GET /api/catalogs
assets/                     ★ vendor 進來（不進 git，由腳本產生）
  fx_catalog.json           Clark
  filter_catalog.json       Clark
  fx/<100 個模板目錄>/       Clark
  stickers/*.png            Anri（OpenMoji）
  fonts/*.ttf               Anri（jf-openhuninn）
  thumbs/                   產生的縮圖
scripts/
  vendor_assets.py          從 Clark/Anri 搬素材進 assets/
  build_thumbnails.py       產縮圖
  export_openapi.py         匯出 OpenAPI 契約
tests/
  conftest.py
  test_chat_log.py
  test_timeline.py
  test_clip_model.py
  test_vf_to_css.py
  test_catalog_filters.py
  test_catalog_templates.py
  test_catalog_stickers.py
  test_catalog_vfx.py
  test_api_catalogs.py
  test_contract_export.py
  fixtures/
    langlive_sample.csv     真實 log 的前 200 行
contracts/openapi/prism-backend-v1.json   重新匯出（舊內容整份取代）
```

---

### Task 1: 專案骨架

刪除舊 `backend/`（`chat_log.py` 在 Task 2 才搬，所以這一步先移出來暫存），建立新的 `pyproject.toml`、`config.py`、FastAPI app 與 health endpoint。

**Files:**
- Delete: `backend/`（整個目錄，但先保留 `backend/adapters/chat_log.py` 與 `backend/domain/model.py` 到暫存）
- Delete: `migrations/`、`alembic.ini`、`compose.yaml`（不再用 Postgres/Alembic/Docker）
- Delete: `tests/`（整個舊測試目錄）
- Delete: `backend/EDITORIAL_RULES_SSOT.md`、`backend/README.md`
- Modify: `pyproject.toml`
- Create: `backend/__init__.py`、`backend/config.py`、`backend/api/__init__.py`、`backend/api/app.py`
- Create: `tests/conftest.py`、`tests/test_api_health.py`

**Interfaces:**
- Produces: `backend.config.Settings`（欄位 `assets_dir: Path`、`data_dir: Path`）、`backend.config.get_settings() -> Settings`、`backend.api.app.create_app() -> FastAPI`

- [ ] **Step 1: 保留兩個要留的檔案，再刪除舊 backend**

```bash
mkdir -p /tmp/prism-keep
cp backend/adapters/chat_log.py /tmp/prism-keep/
cp backend/domain/model.py /tmp/prism-keep/
cp backend/application/generate_project.py /tmp/prism-keep/

git rm -r --quiet backend migrations tests alembic.ini compose.yaml
mkdir -p backend/api/routes backend/domain backend/catalog backend/ingest tests/fixtures
touch backend/__init__.py backend/api/__init__.py backend/api/routes/__init__.py \
      backend/domain/__init__.py backend/catalog/__init__.py backend/ingest/__init__.py
```

- [ ] **Step 2: 改寫 pyproject.toml**

```toml
[project]
name = "prism-backend"
version = "0.3.0"
description = "PRISM backend: livestream highlight pipeline with an editable multi-track clip model"
requires-python = ">=3.12,<3.13"
dependencies = [
  "fastapi>=0.128,<1",
  "pydantic>=2.12,<3",
  "pydantic-settings>=2.12,<3",
  "uvicorn>=0.35,<1",
]

[dependency-groups]
dev = [
  "httpx>=0.28,<1",
  "pytest>=8.4,<9",
]

[build-system]
requires = ["setuptools>=75"]
build-backend = "setuptools.build_meta"

[tool.setuptools.packages.find]
include = ["backend*"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

- [ ] **Step 3: 寫 config.py（唯一的路徑真相）**

```python
# backend/config.py
"""所有檔案系統路徑的唯一來源。

Clark 與 Anri 都用 cwd-relative 的 Path("assets/...")，換個工作目錄就炸。
這裡把路徑集中成可注入的設定，其他模組一律從這裡取。
"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PRISM_", env_file=".env", extra="ignore")

    assets_dir: Path = _REPO_ROOT / "assets"
    data_dir: Path = _REPO_ROOT / ".local" / "data"

    @property
    def fx_catalog_path(self) -> Path:
        return self.assets_dir / "fx_catalog.json"

    @property
    def filter_catalog_path(self) -> Path:
        return self.assets_dir / "filter_catalog.json"

    @property
    def stickers_dir(self) -> Path:
        return self.assets_dir / "stickers"

    @property
    def fx_templates_dir(self) -> Path:
        return self.assets_dir / "fx"

    @property
    def thumbs_dir(self) -> Path:
        return self.assets_dir / "thumbs"


@lru_cache
def get_settings() -> Settings:
    return Settings()
```

- [ ] **Step 4: 寫 FastAPI app 與 health test**

```python
# backend/api/app.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


def create_app() -> FastAPI:
    app = FastAPI(title="PRISM Backend", version="0.3.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],  # vite dev server
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
```

```python
# tests/conftest.py
import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())
```

```python
# tests/test_api_health.py
def test_health_returns_ok(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
```

- [ ] **Step 5: 跑測試**

Run: `uv sync --dev && uv run pytest tests/test_api_health.py -v`
Expected: PASS

- [ ] **Step 6: 驗證 ffmpeg 前置條件**

Run: `ffmpeg -filters | grep -c drawtext`
Expected: `1`。若得到 `0`，先執行 `brew install homebrew-ffmpeg/ffmpeg/ffmpeg`，否則後續所有字幕與縮圖工作都會失敗。

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "refactor(backend)!: drop fixture-only foundation, scaffold new backend

舊 backend 的骨架完整但能力是空的（worker 只吐 fixture）。整包移除，
改以 FastAPI + Pydantic 重建，domain 對齊前端的多軌 Clip 模型。

BREAKING CHANGE: 移除 Postgres/Alembic/Docker 與舊 OpenAPI 契約。"
```

---

### Task 2: 保留 Lang Live Kibana CSV parser

`chat_log.py` 是三個專案裡唯一讀得懂 `~/langlive-hackathon-data/*_log.csv` 的程式碼。它依賴舊 domain 的三個型別，把那些型別最小化重建到 `backend/ingest/events.py`，讓 parser 可獨立運作。

**Files:**
- Create: `backend/ingest/events.py`
- Create: `backend/ingest/chat_log.py`（從 `/tmp/prism-keep/chat_log.py` 搬入，只改 import）
- Create: `tests/fixtures/langlive_sample.csv`
- Create: `tests/test_chat_log.py`

**Interfaces:**
- Produces:
  - `AudienceEventKind(str, Enum)`：`CHAT="chat"` / `GIFT="gift"` / `VIEWERS="viewers"` / `STICKER="sticker"` / `SYSTEM="system"`
  - `AudienceEvent`：frozen dataclass，欄位 `event_id: str`、`at_ms: int`、`kind: AudienceEventKind`、`author: str|None`、`text: str|None`、`gift_name: str|None`、`gift_units: int=0`、`gift_value: float|None`、`confidence: float=1.0`
  - `ChatLogReadResult`：frozen dataclass，欄位 `locator: str`、`format: str`、`content_sha256: str`、`record_count: int`、`events: tuple[AudienceEvent, ...]`、`alignment_method: str`、`alignment_offset_ms: int`、`time_origin: str|None`、`warnings: tuple[str, ...]`
  - `AutoDetectChatLogReader.read(path: Path, *, video_duration_ms: int) -> ChatLogReadResult`

- [ ] **Step 1: 寫 events.py（最小化重建 chat_log.py 需要的型別）**

```python
# backend/ingest/events.py
"""chat_log.py 需要的最小型別集合。

從舊 backend/domain/model.py 抽出，只保留 audience event 相關的部分。
時間在這一層仍是 integer milliseconds（parser 的原生單位）；
轉成 domain 的秒是 Phase 2 的事。
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math


class DomainValidationError(ValueError):
    """輸入違反不變量。"""


def _require_id(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise DomainValidationError(f"{field_name} must be a non-empty string")


def _require_finite(value: float, field_name: str) -> None:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        raise DomainValidationError(f"{field_name} must be a finite number")


class AudienceEventKind(str, Enum):
    CHAT = "chat"
    GIFT = "gift"
    VIEWERS = "viewers"
    STICKER = "sticker"
    SYSTEM = "system"


@dataclass(frozen=True, slots=True)
class AudienceEvent:
    event_id: str
    at_ms: int
    kind: AudienceEventKind
    author: str | None = None
    text: str | None = None
    gift_name: str | None = None
    gift_units: int = 0
    gift_value: float | None = None
    confidence: float = 1.0

    def __post_init__(self) -> None:
        _require_id(self.event_id, "event_id")
        if not isinstance(self.at_ms, int) or isinstance(self.at_ms, bool) or self.at_ms < 0:
            raise DomainValidationError("audience event at_ms must be a non-negative integer")
        if not isinstance(self.kind, AudienceEventKind):
            raise DomainValidationError("audience event kind is invalid")
        if not isinstance(self.gift_units, int) or isinstance(self.gift_units, bool) or self.gift_units < 0:
            raise DomainValidationError("gift_units must be a non-negative integer")
        if self.gift_value is not None:
            _require_finite(self.gift_value, "gift_value")
            if self.gift_value < 0:
                raise DomainValidationError("gift_value cannot be negative")
        _require_finite(self.confidence, "confidence")
        if not 0.0 <= self.confidence <= 1.0:
            raise DomainValidationError("confidence must be between 0 and 1")


@dataclass(frozen=True, slots=True)
class ChatLogReadResult:
    locator: str
    format: str
    content_sha256: str
    record_count: int
    events: tuple[AudienceEvent, ...]
    alignment_method: str = "embedded-relative-timestamp"
    alignment_offset_ms: int = 0
    time_origin: str | None = None
    warnings: tuple[str, ...] = ()
```

- [ ] **Step 2: 搬 chat_log.py 並改 import**

```bash
cp /tmp/prism-keep/chat_log.py backend/ingest/chat_log.py
```

把檔案開頭這兩行：

```python
from backend.application.generate_project import ChatLogReadResult
from backend.domain.model import AudienceEvent, AudienceEventKind, DomainValidationError
```

改成：

```python
from backend.ingest.events import (
    AudienceEvent,
    AudienceEventKind,
    ChatLogReadResult,
    DomainValidationError,
)
```

其餘內容一行都不要改。

- [ ] **Step 3: 建立真實 log 的 fixture**

```bash
head -200 "$HOME/langlive-hackathon-data/3654414_log.csv" > tests/fixtures/langlive_sample.csv
wc -l tests/fixtures/langlive_sample.csv
```

Expected: `200 tests/fixtures/langlive_sample.csv`

- [ ] **Step 4: 寫測試**

fixture 只有 200 行，可能不含 `owner_leave` 事件（parser 需要它做時間對齊）。因此測試分兩種：真實檔案能被讀且不崩、以及一個手工組出的完整最小案例。

```python
# tests/test_chat_log.py
import json
from pathlib import Path

import pytest

from backend.ingest.chat_log import AutoDetectChatLogReader, ChatLogFormatError
from backend.ingest.events import AudienceEventKind

FIXTURE = Path(__file__).parent / "fixtures" / "langlive_sample.csv"


def _row(payload: dict) -> dict:
    return {"@timestamp": "", "message": json.dumps(payload), "msg": payload.get("msg", "")}


def _write_csv(path: Path, payloads: list[dict]) -> None:
    import csv

    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["@timestamp", "message", "msg"])
        writer.writeheader()
        for p in payloads:
            writer.writerow(_row(p))


def test_lang_live_csv_needs_owner_leave_for_alignment(tmp_path):
    """沒有 owner_leave 就無法把絕對 UTC 推回影片時間，必須明確報錯而不是猜。"""
    path = tmp_path / "no_owner_leave.csv"
    _write_csv(path, [{"msg": "msg", "time": "2026-06-17T13:00:00.000Z", "content": {"msg": "hi"}}])

    with pytest.raises(ChatLogFormatError, match="owner_leave"):
        AutoDetectChatLogReader().read(path, video_duration_ms=60_000)


def test_lang_live_csv_aligns_chat_to_video_time(tmp_path):
    """owner_leave 減影片長度 = 影片 0ms。落在這個窗內的 display chat 才算數。"""
    path = tmp_path / "aligned.csv"
    _write_csv(
        path,
        [
            {"msg": "owner_leave", "time": "2026-06-17T13:01:00.000Z"},
            # 影片 0ms = 13:00:00；這則在 13:00:30 → 影片 30000ms
            {"msg": "msg", "time": "2026-06-17T13:00:30.000Z",
             "content": {"msg": "笑死", "nickname": "阿明"}},
            # 系統事件，必須被忽略
            {"msg": "relation_pfid_notmatch", "time": "2026-06-17T13:00:31.000Z"},
        ],
    )

    result = AutoDetectChatLogReader().read(path, video_duration_ms=60_000)

    assert result.format == "lang-live-kibana-csv"
    assert result.alignment_method == "owner_leave-minus-video-duration"
    chats = [e for e in result.events if e.kind is AudienceEventKind.CHAT]
    assert len(chats) == 1
    assert chats[0].at_ms == 30_000
    assert chats[0].text == "笑死"


def test_real_langlive_csv_parses_without_crashing():
    """真實的 Kibana CSV 前 200 行：系統 log 混雜、可能沒有 owner_leave。
    不論成功或明確報錯都可以，但不得拋出非預期的例外。"""
    reader = AutoDetectChatLogReader()
    try:
        result = reader.read(FIXTURE, video_duration_ms=4_438_633)
    except ChatLogFormatError:
        return  # 前 200 行沒有 owner_leave 是正常的
    assert result.format == "lang-live-kibana-csv"
    assert result.record_count > 0
```

- [ ] **Step 5: 跑測試**

Run: `uv run pytest tests/test_chat_log.py -v`
Expected: 3 passed

若 `test_lang_live_csv_aligns_chat_to_video_time` 失敗，先讀 `backend/ingest/chat_log.py` 的 `_lang_live_csv()`，確認它從 payload 的哪個欄位取 chat 內容與作者（測試裡的 `content.msg` / `content.nickname` 是依據 `_event()` 推測的，實作為準）。**修測試，不要修 parser** —— parser 是唯一能讀懂真實格式的程式碼，它是對的。

- [ ] **Step 6: Commit**

```bash
git add backend/ingest tests/test_chat_log.py tests/fixtures/langlive_sample.csv
git commit -m "feat(ingest): keep the Lang Live Kibana CSV parser

三個專案裡唯一讀得懂 Lang Live Kibana log 的程式碼。抽出它依賴的
最小型別集合，讓它獨立於已刪除的舊 domain 運作。"
```

---

### Task 3: Domain — 時間座標換算

前端的 `VideoSegment` 用來源時間、所有 `TrackItem` 用成品時間。這對換算是整個後端的地基，也是硬不變量 `program_duration = Σ(srcEnd - srcStart)` 的所在。

**Files:**
- Create: `backend/domain/timeline.py`
- Create: `tests/test_timeline.py`

**Interfaces:**
- Produces:
  - `SegmentSpan`：frozen dataclass，欄位 `src_start: float`、`src_end: float`、`prog_start: float`、`prog_end: float`
  - `build_spans(segments: Sequence[HasSrcRange]) -> list[SegmentSpan]`
  - `program_duration(segments: Sequence[HasSrcRange]) -> float`
  - `program_to_source(spans: Sequence[SegmentSpan], t: float) -> float | None`
  - `source_to_program(spans: Sequence[SegmentSpan], t: float) -> float | None`
  - `HasSrcRange` protocol：任何有 `src_start: float` / `src_end: float` 的物件

- [ ] **Step 1: 寫失敗的測試**

```python
# tests/test_timeline.py
from dataclasses import dataclass

import pytest

from backend.domain.timeline import (
    build_spans,
    program_duration,
    program_to_source,
    source_to_program,
)


@dataclass(frozen=True)
class Seg:
    src_start: float
    src_end: float


SEGS = [Seg(10.0, 20.0), Seg(100.0, 105.0), Seg(50.0, 52.5)]
# 成品時間軸：[0,10) 來自 10-20；[10,15) 來自 100-105；[15,17.5) 來自 50-52.5


def test_program_duration_is_sum_of_segment_lengths():
    """硬不變量：成品總長 = Σ(srcEnd - srcStart)。轉場不得改變它。"""
    assert program_duration(SEGS) == pytest.approx(17.5)


def test_program_duration_of_empty_is_zero():
    assert program_duration([]) == 0.0


def test_build_spans_lays_segments_end_to_end():
    spans = build_spans(SEGS)
    assert [(s.prog_start, s.prog_end) for s in spans] == [
        (0.0, 10.0),
        (10.0, 15.0),
        (15.0, 17.5),
    ]
    assert spans[-1].prog_end == pytest.approx(program_duration(SEGS))


def test_program_to_source_maps_into_the_right_segment():
    spans = build_spans(SEGS)
    assert program_to_source(spans, 0.0) == pytest.approx(10.0)
    assert program_to_source(spans, 9.999) == pytest.approx(19.999)
    assert program_to_source(spans, 10.0) == pytest.approx(100.0)  # 段落邊界屬於後段
    assert program_to_source(spans, 16.0) == pytest.approx(51.0)


def test_program_to_source_outside_the_timeline_is_none():
    spans = build_spans(SEGS)
    assert program_to_source(spans, -0.1) is None
    assert program_to_source(spans, 17.5) is None  # 半開區間，尾端不含


def test_source_to_program_is_the_inverse():
    spans = build_spans(SEGS)
    for t in (10.0, 15.5, 100.0, 104.9, 50.0, 52.4):
        p = source_to_program(spans, t)
        assert p is not None
        assert program_to_source(spans, p) == pytest.approx(t)


def test_source_time_not_used_by_any_segment_is_none():
    spans = build_spans(SEGS)
    assert source_to_program(spans, 30.0) is None  # 沒有段落涵蓋 30s
    assert source_to_program(spans, 20.0) is None  # 第一段的 end 是半開的
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_timeline.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'backend.domain.timeline'`

- [ ] **Step 3: 實作**

```python
# backend/domain/timeline.py
"""來源時間 ↔ 成品時間的換算。

前端的 VideoSegment 用來源時間（原片秒數），所有 TrackItem 用成品時間
（剪接拼起來之後的秒數）。後端是這個換算的唯一真相來源。

硬不變量：program_duration = Σ(srcEnd - srcStart)。
轉場只在段落邊界內做（fade out/in），不消耗時間；xfade 型轉場會吃掉
重疊時間、破壞這條不變量，因此不允許。

所有區間都是半開的 [start, end)。
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


class HasSrcRange(Protocol):
    src_start: float
    src_end: float


@dataclass(frozen=True, slots=True)
class SegmentSpan:
    """一個 segment 同時在來源與成品兩個座標系上的位置。"""

    src_start: float
    src_end: float
    prog_start: float
    prog_end: float


def program_duration(segments: Sequence[HasSrcRange]) -> float:
    return float(sum(s.src_end - s.src_start for s in segments))


def build_spans(segments: Sequence[HasSrcRange]) -> list[SegmentSpan]:
    """把 segments 依序首尾相接地攤在成品時間軸上。"""
    spans: list[SegmentSpan] = []
    cursor = 0.0
    for s in segments:
        duration = s.src_end - s.src_start
        spans.append(
            SegmentSpan(
                src_start=s.src_start,
                src_end=s.src_end,
                prog_start=cursor,
                prog_end=cursor + duration,
            )
        )
        cursor += duration
    return spans


def program_to_source(spans: Sequence[SegmentSpan], t: float) -> float | None:
    """成品時間 → 來源時間。落在時間軸之外回 None。"""
    for span in spans:
        if span.prog_start <= t < span.prog_end:
            return span.src_start + (t - span.prog_start)
    return None


def source_to_program(spans: Sequence[SegmentSpan], t: float) -> float | None:
    """來源時間 → 成品時間。沒有任何 segment 涵蓋這個時間點時回 None。

    同一個來源時間可能被多個 segment 使用（同一段被剪進去兩次），
    這時回傳第一個涵蓋它的 segment。
    """
    for span in spans:
        if span.src_start <= t < span.src_end:
            return span.prog_start + (t - span.src_start)
    return None
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_timeline.py -v`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add backend/domain/timeline.py tests/test_timeline.py
git commit -m "feat(domain): add source-to-program time mapping

硬不變量 program_duration = Σ(srcEnd - srcStart)，是整個 render
compiler 的地基：所有 overlay 掛在成品時間軸上，總長一漂移就全部錯位。"
```

---

### Task 4: Domain — Clip 多軌模型

以 `web/src/types/index.ts` 為準的 Pydantic 模型。JSON 一律 camelCase。

**Files:**
- Create: `backend/domain/clip.py`
- Create: `tests/test_clip_model.py`

**Interfaces:**
- Produces（全部繼承自一個共用的 camelCase base）：
  - `Clip`：`id: str`、`sessionId: str`、`title: str`、`coverAt: float | None`、`segments: list[VideoSegment]`、`tracks: list[Track]`
  - `VideoSegment`：`id`、`srcStart: float`、`srcEnd: float`、`transitionOut: str | None`、`score: float`、`signalLabel: str`、`trigUser: str`、`trigText: str`
  - `Track`：`id`、`kind: Literal["text","sticker","vfx","filter"]`、`hidden: bool`、`locked: bool`、`items: list[TrackItem]`
  - `TextItem` / `StickerItem` / `VfxItem` / `FilterItem`，以 `kind` 為 discriminator
  - `TextStyle`、`TextSpan`
  - `Clip.program_duration() -> float`

- [ ] **Step 1: 寫失敗的測試**

```python
# tests/test_clip_model.py
import pytest
from pydantic import ValidationError

from backend.domain.clip import Clip

CLIP_JSON = {
    "id": "clip1",
    "sessionId": "sess1",
    "title": "抖內暴衝的那三分鐘",
    "coverAt": 2.0,
    "segments": [
        {
            "id": "seg1", "srcStart": 100.0, "srcEnd": 115.0,
            "transitionOut": "淡入淡出", "score": 8.2,
            "signalLabel": "暴衝", "trigUser": "阿明", "trigText": "666",
        },
        {
            "id": "seg2", "srcStart": 300.0, "srcEnd": 310.0,
            "transitionOut": None, "score": 6.1,
            "signalLabel": "爆笑", "trigUser": "小華", "trigText": "笑死",
        },
    ],
    "tracks": [
        {
            "id": "t-text", "kind": "text", "hidden": False, "locked": False,
            "items": [{
                "id": "tx1", "kind": "text", "start": 1.0, "end": 4.0,
                "text": "抖內暴衝現場直擊", "x": 50.0, "y": 12.0,
                "style": {
                    "templateId": None, "fontFamily": "jf-openhuninn",
                    "fontSize": 64, "color": "#ffffff", "strokeWidth": 4,
                    "strokeColor": "#000000", "shadow": True,
                    "align": "center", "scale": 100.0,
                },
                "spans": [{"start": 2, "length": 2, "color": "#a855f7"}],
            }],
        },
        {
            "id": "t-filter", "kind": "filter", "hidden": False, "locked": False,
            "items": [{"id": "f1", "kind": "filter", "start": 0.0,
                       "end": 25.0, "filterId": "color-01-vivid"}],
        },
    ],
}


def test_clip_parses_frontend_json():
    clip = Clip.model_validate(CLIP_JSON)
    assert clip.title == "抖內暴衝的那三分鐘"
    assert len(clip.segments) == 2
    assert clip.tracks[0].items[0].text == "抖內暴衝現場直擊"
    assert clip.tracks[0].items[0].spans[0].color == "#a855f7"
    assert clip.tracks[1].items[0].filter_id == "color-01-vivid"


def test_clip_program_duration_is_the_invariant():
    clip = Clip.model_validate(CLIP_JSON)
    assert clip.program_duration() == pytest.approx(25.0)  # 15 + 10


def test_clip_serialises_back_to_camel_case():
    """後端吐回去的 JSON 必須跟前端型別完全一致，否則前端接不上。"""
    clip = Clip.model_validate(CLIP_JSON)
    out = clip.model_dump(by_alias=True)
    assert out["sessionId"] == "sess1"
    assert out["segments"][0]["srcStart"] == 100.0
    assert out["segments"][0]["transitionOut"] == "淡入淡出"
    assert out["tracks"][0]["items"][0]["style"]["templateId"] is None
    assert out["tracks"][1]["items"][0]["filterId"] == "color-01-vivid"


def test_track_item_discriminated_by_kind():
    """kind 決定 item 的形狀。給 filter item 塞 text 欄位必須被拒絕。"""
    bad = {
        **CLIP_JSON,
        "tracks": [{
            "id": "t", "kind": "filter", "hidden": False, "locked": False,
            "items": [{"id": "x", "kind": "filter", "start": 0.0, "end": 1.0}],
        }],
    }
    with pytest.raises(ValidationError):
        Clip.model_validate(bad)  # filter item 少了 filterId


def test_segment_with_inverted_range_is_rejected():
    bad = {**CLIP_JSON, "segments": [
        {"id": "s", "srcStart": 10.0, "srcEnd": 5.0, "transitionOut": None,
         "score": 1.0, "signalLabel": "x", "trigUser": "y", "trigText": "z"},
    ]}
    with pytest.raises(ValidationError, match="srcEnd"):
        Clip.model_validate(bad)


def test_item_with_inverted_range_is_rejected():
    bad = {**CLIP_JSON, "tracks": [{
        "id": "t", "kind": "filter", "hidden": False, "locked": False,
        "items": [{"id": "f", "kind": "filter", "start": 9.0, "end": 3.0,
                   "filterId": "color-01-vivid"}],
    }]}
    with pytest.raises(ValidationError, match="end"):
        Clip.model_validate(bad)
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_clip_model.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'backend.domain.clip'`

- [ ] **Step 3: 實作**

```python
# backend/domain/clip.py
"""Canonical model：直接對齊 web/src/types/index.ts。

這是後端唯一的剪輯模型。舊 PRISM 的 EditableHighlightProject、Clark 的 EDL、
Anri 的 ClipPlan 全部收斂到它 —— 那三者都是這個多軌模型的特例。

座標系：
  VideoSegment.src_start/src_end  → 來源時間（原片秒數）
  所有 TrackItem.start/end        → 成品時間軸秒數
換算見 backend/domain/timeline.py。

JSON 一律 camelCase，因為前端型別是契約基準。
"""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel

from backend.domain.timeline import program_duration


class _Model(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )


class VideoSegment(_Model):
    id: str
    src_start: float
    src_end: float
    transition_out: str | None = None
    score: float = 0.0
    signal_label: str = ""
    trig_user: str = ""
    trig_text: str = ""

    @model_validator(mode="after")
    def _check_range(self) -> "VideoSegment":
        if self.src_end <= self.src_start:
            raise ValueError("srcEnd must be greater than srcStart")
        return self


class TextSpan(_Model):
    """重點字：對文字內容的字元範圍套色。"""

    start: int = Field(ge=0)
    length: int = Field(gt=0)
    color: str


class TextStyle(_Model):
    template_id: str | None = None  # 花字模板；None = 純文字
    font_family: str = "jf-openhuninn"
    font_size: int = 64
    color: str = "#ffffff"
    stroke_width: int = 0
    stroke_color: str = "#000000"
    shadow: bool = False
    align: Literal["left", "center", "right"] = "center"
    scale: float = Field(default=100.0, ge=40.0, le=150.0)


class _ItemBase(_Model):
    id: str
    start: float = Field(ge=0.0)
    end: float

    @model_validator(mode="after")
    def _check_range(self) -> "_ItemBase":
        if self.end <= self.start:
            raise ValueError("end must be greater than start")
        return self


class TextItem(_ItemBase):
    kind: Literal["text"]
    text: str
    x: float = Field(ge=0.0, le=100.0)
    y: float = Field(ge=0.0, le=100.0)
    style: TextStyle
    spans: list[TextSpan] = Field(default_factory=list)


class StickerItem(_ItemBase):
    kind: Literal["sticker"]
    asset_id: str
    x: float = Field(ge=0.0, le=100.0)
    y: float = Field(ge=0.0, le=100.0)
    scale: float = Field(default=100.0, ge=40.0, le=150.0)


class VfxItem(_ItemBase):
    kind: Literal["vfx"]
    effect_id: str
    intensity: float = Field(default=100.0, ge=40.0, le=150.0)


class FilterItem(_ItemBase):
    kind: Literal["filter"]
    filter_id: str


TrackItem = Annotated[
    TextItem | StickerItem | VfxItem | FilterItem,
    Field(discriminator="kind"),
]


class Track(_Model):
    """tracks[0] 是螢幕最上層（前端型別註解：top-to-bottom as they stack on screen）。
    render compiler 疊圖時必須反向遍歷。
    """

    id: str
    kind: Literal["text", "sticker", "vfx", "filter"]
    hidden: bool = False
    locked: bool = False
    items: list[TrackItem] = Field(default_factory=list)


class Clip(_Model):
    id: str
    session_id: str
    title: str
    cover_at: float | None = None
    segments: list[VideoSegment] = Field(default_factory=list)
    tracks: list[Track] = Field(default_factory=list)

    def program_duration(self) -> float:
        """成品總長。硬不變量：等於 Σ(srcEnd - srcStart)。"""
        return program_duration(self.segments)
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_clip_model.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add backend/domain/clip.py tests/test_clip_model.py
git commit -m "feat(domain): add the canonical multi-track Clip model

直接對齊 web/src/types/index.ts。前端型別是最泛化的超集，後端實作它的
子集，因此前端零改動。JSON 用 camelCase。"
```

---

### Task 5: ffmpeg vf → CSS filter

前端的 `FilterAsset` 需要 `cssFilter`（在 `<video>` 上做即時預覽近似），但 Clark 的 catalog 只有 `vf`。把 Clark 寫在 `dcut/webedit/index.html:859` 的 `vfToCss()` 移植成 Python 純函式。

**Files:**
- Create: `backend/catalog/vf_to_css.py`
- Create: `tests/test_vf_to_css.py`

**Interfaces:**
- Produces: `vf_to_css(vf: str) -> str`（回傳 CSS `filter` 屬性值；無可對應的效果時回 `"none"`）

- [ ] **Step 1: 寫失敗的測試**

```python
# tests/test_vf_to_css.py
from backend.catalog.vf_to_css import vf_to_css


def test_eq_maps_to_saturate_contrast_brightness():
    css = vf_to_css("eq=saturation=1.28:contrast=1.06:brightness=0.01")
    assert "saturate(1.280)" in css
    assert "contrast(1.060)" in css
    assert "brightness(1.010)" in css  # ffmpeg 的 brightness 是加法，CSS 是乘法


def test_curves_vintage_maps_to_sepia():
    css = vf_to_css("curves=preset=vintage,eq=saturation=0.9,vignette=PI/5")
    assert "sepia(" in css
    assert "saturate(" in css


def test_negate_maps_to_invert():
    assert "invert(1)" in vf_to_css("negate")


def test_hue_rotation_in_degrees():
    assert "hue-rotate(18.0deg)" in vf_to_css("eq=saturation=1.7,hue=h=18")


def test_geometric_and_temporal_filters_are_ignored():
    """crop/scale/setpts 是幾何與時間變換，CSS filter 表達不了，直接略過。"""
    assert vf_to_css("crop=iw-60:ih-60:30:30,scale=1080:1920") == "none"


def test_empty_vf_is_none():
    assert vf_to_css("") == "none"


def test_all_clark_filters_produce_valid_css():
    """58 支對外提供的濾鏡，每一支都要能算出 CSS（或明確的 none）。"""
    from backend.catalog.filters import load_filters

    for f in load_filters():
        assert isinstance(f.css_filter, str)
        assert f.css_filter  # 不得是空字串
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_vf_to_css.py -v`
Expected: FAIL — `ModuleNotFoundError`

（最後一個測試會因為 `backend.catalog.filters` 還不存在而失敗，Task 6 完成後才會通過。這是刻意的 —— 它是跨任務的契約檢查。）

- [ ] **Step 3: 實作**

```python
# backend/catalog/vf_to_css.py
"""ffmpeg 濾鏡鏈 → 等效的 CSS filter（前端即時預覽用）。

移植自 Clark 的 dcut/webedit/index.html:859 vfToCss()。

這是「近似」不是「等價」：色彩類的 filter 有合理的 CSS 對應，
幾何（crop/scale）與時間（setpts）類的沒有，一律略過。
前端拿它在 <video> 上做即時預覽，真正的成品仍由 ffmpeg 用原始的 vf 渲染。
"""
from __future__ import annotations

import math
import re

_NUM = re.compile(r"-?\d+(?:\.\d+)?")


def _num(s: str) -> float:
    m = _NUM.search(s or "")
    return float(m.group(0)) if m else 0.0


def _split_args(arg: str) -> dict[str, str]:
    kv: dict[str, str] = {}
    for part in arg.split(":"):
        j = part.find("=")
        if j > 0:
            kv[part[:j].strip()] = part[j + 1 :].strip()
    return kv


def vf_to_css(vf: str) -> str:
    sat = con = bri = 1.0
    hue = sep = blur = 0.0
    inv = False

    for part in (vf or "").split(","):
        part = part.strip()
        if not part:
            continue
        eq = part.find("=")
        name = part if eq < 0 else part[:eq]
        kv = _split_args("" if eq < 0 else part[eq + 1 :])

        if name == "eq":
            if "saturation" in kv:
                sat *= _num(kv["saturation"])
            if "contrast" in kv:
                con *= _num(kv["contrast"])
            if "brightness" in kv:
                # ffmpeg 的 brightness 是加法偏移（-1..1），CSS 的是乘法
                bri *= 1.0 + _num(kv["brightness"])
        elif name == "colorbalance":
            rs, gs, bs = _num(kv.get("rs", "0")), _num(kv.get("gs", "0")), _num(kv.get("bs", "0"))
            if rs - bs > 0:
                sep += min(0.5, (rs - bs) * 1.4)
            hue += (bs - rs) * 70 + gs * 22
        elif name == "hue":
            if "s" in kv:
                sat *= _num(kv["s"])
            if "h" in kv:
                hue += _num(kv["h"])
            if "H" in kv:
                hue += _num(kv["H"]) * 180 / math.pi
        elif name == "curves":
            preset = kv.get("preset", "")
            if preset == "vintage":
                sep += 0.35
                con *= 1.03
                sat *= 0.9
            elif preset == "cross_process":
                sat *= 1.2
                con *= 1.1
                hue += -8
            elif "contrast" in preset:
                con *= 1.2
            elif preset == "lighter":
                bri *= 1.08
            elif preset == "darker":
                bri *= 0.92
        elif name == "colorchannelmixer":
            sep += 0.6
            sat *= 0.65
        elif name == "negate":
            inv = True
        elif name == "gblur":
            blur += min(4.0, _num(kv.get("sigma", "1")) * 0.6)
        # crop / scale / setpts / tblend / tmix / lagfun / vignette / noise …
        # 幾何、時間與紋理類：CSS filter 表達不了，略過

    out: list[str] = []
    if inv:
        out.append("invert(1)")
    if abs(sat - 1) > 0.005:
        out.append(f"saturate({sat:.3f})")
    if abs(con - 1) > 0.005:
        out.append(f"contrast({con:.3f})")
    if abs(bri - 1) > 0.005:
        out.append(f"brightness({bri:.3f})")
    if abs(hue) > 0.5:
        out.append(f"hue-rotate({hue:.1f}deg)")
    if sep > 0.01:
        out.append(f"sepia({min(1.0, sep):.3f})")
    if blur > 0.05:
        out.append(f"blur({blur:.1f}px)")

    return " ".join(out) if out else "none"
```

- [ ] **Step 4: 跑測試（最後一個仍會失敗，正常）**

Run: `uv run pytest tests/test_vf_to_css.py -v -k "not all_clark"`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add backend/catalog/vf_to_css.py tests/test_vf_to_css.py
git commit -m "feat(catalog): port dcut's vfToCss to python

前端的 FilterAsset 需要 cssFilter 做即時預覽，但 Clark 的 catalog 只有
ffmpeg 的 vf。移植他寫在 index.html 的轉換函式。"
```

---

### Task 6: vendor 素材腳本

把 Clark 與 Anri 的素材複製進 `assets/`。素材不進 git（太大：100 個模板目錄 + PNG），由腳本從上層目錄重建。

**Files:**
- Create: `scripts/vendor_assets.py`
- Modify: `.gitignore`（加 `assets/`、`.local/`）

**Interfaces:**
- Produces: `assets/fx_catalog.json`、`assets/filter_catalog.json`、`assets/fx/<100 目錄>`、`assets/stickers/*.png`、`assets/fonts/*.ttf`

- [ ] **Step 1: 寫腳本**

```python
# scripts/vendor_assets.py
"""把 Clark 與 Anri 的素材複製進 assets/。

素材不進 git（100 個模板目錄 + 圖檔），由這支腳本從上層的 hackathon 目錄重建。
刻意不搬 BGM —— Kevin MacLeod 的曲目是 CC BY 4.0（非 CC0），對外發布需署名，
本版不做 BGM。

用法：
    uv run python scripts/vendor_assets.py
    uv run python scripts/vendor_assets.py --hackathon-root /path/to/Hackathon
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_HACKATHON_ROOT = REPO_ROOT.parent


def _copy_tree(src: Path, dst: Path, label: str) -> int:
    if not src.exists():
        sys.exit(f"❌ 找不到 {label}：{src}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    return sum(1 for _ in dst.rglob("*") if _.is_file())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hackathon-root", type=Path, default=DEFAULT_HACKATHON_ROOT)
    args = ap.parse_args()

    clark = args.hackathon_root / "Clark-hackathon"
    anri = args.hackathon_root / "anri-hackathon"
    assets = REPO_ROOT / "assets"
    assets.mkdir(exist_ok=True)

    # Clark：兩份 catalog + 100 個花字模板目錄
    for name in ("fx_catalog.json", "filter_catalog.json"):
        src = clark / "dcut" / name
        if not src.exists():
            sys.exit(f"❌ 找不到 Clark 的 {name}：{src}")
        shutil.copy2(src, assets / name)
        print(f"✅ {name}")

    n = _copy_tree(clark / "videos" / "fx", assets / "fx", "Clark 的花字模板")
    print(f"✅ fx/ — {n} 個檔案")

    # Anri：貼圖與字型（不含 BGM）
    anri_index = anri / "assets" / "index.json"
    if not anri_index.exists():
        sys.exit(
            f"❌ 找不到 Anri 的素材索引：{anri_index}\n"
            f"   他的素材需要先下載：cd {anri} && python tools/fetch_assets.py --yes"
        )
    index = json.loads(anri_index.read_text(encoding="utf-8"))

    kept: list[dict] = []
    for kind, subdir in (("sticker", "stickers"), ("font", "fonts")):
        (assets / subdir).mkdir(exist_ok=True)
        for a in index["assets"]:
            if a["kind"] != kind:
                continue
            src = anri / "assets" / a["file"]
            if not src.exists():
                sys.exit(f"❌ 找不到 Anri 的素材檔：{src}（請先跑他的 tools/fetch_assets.py）")
            shutil.copy2(src, assets / a["file"])
            kept.append(a)
        print(f"✅ {subdir}/ — {sum(1 for a in kept if a['kind'] == kind)} 個檔案")

    # 保留授權資訊（OpenMoji CC BY-SA 4.0 / jf-openhuninn OFL 1.1）
    (assets / "index.json").write_text(
        json.dumps({"assets": kept}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"✅ index.json — {len(kept)} 筆（含授權來源）")
    print("\n未搬入 BGM：Kevin MacLeod / incompetech.com 為 CC BY 4.0，需署名，本版不做。")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 更新 .gitignore**

在 `.gitignore` 末尾加上：

```
assets/
.local/
.venv/
__pycache__/
```

- [ ] **Step 3: 執行並驗證**

Run: `uv run python scripts/vendor_assets.py`

Expected:
```
✅ fx_catalog.json
✅ filter_catalog.json
✅ fx/ — 400 個檔案
✅ stickers/ — 12 個檔案
✅ fonts/ — 1 個檔案
✅ index.json — 13 筆（含授權來源）
```

驗證數量：

Run: `ls assets/fx | wc -l && ls assets/stickers | wc -l`
Expected: `100` 和 `12`

若 Anri 的素材不存在，腳本會告訴你先去他的 repo 跑 `python tools/fetch_assets.py --yes`（一次性網路下載）。

- [ ] **Step 4: Commit**

```bash
git add scripts/vendor_assets.py .gitignore
git commit -m "feat(assets): vendor dcut templates and anri stickers

素材不進 git，由腳本從上層 hackathon 目錄重建。刻意不搬 BGM
（Kevin MacLeod 的曲目是 CC BY 4.0 需署名，本版不做）。"
```

---

### Task 7: Catalog — 濾鏡（58 支）

Clark 的 100 支濾鏡依可行性分類，只對外提供能真的當「時間塊」用的 58 支。

**Files:**
- Create: `backend/catalog/models.py`
- Create: `backend/catalog/filters.py`
- Create: `tests/test_catalog_filters.py`

**Interfaces:**
- Consumes: `backend.catalog.vf_to_css.vf_to_css`、`backend.config.get_settings`
- Produces:
  - `FilterAsset`：`id: str`、`family: str`、`name: str`、`vf: str`、`css_filter: str`、`tint: str`、`thumbnail_url: str`、`needs_overlay: bool`
  - `load_filters() -> list[FilterAsset]`（58 支）
  - `classify_filter(raw: dict) -> Literal["direct", "overlay", "retime", "face"]`

- [ ] **Step 1: 寫失敗的測試**

```python
# tests/test_catalog_filters.py
import pytest

from backend.catalog.filters import classify_filter, load_filters


def test_pure_colour_filter_is_direct():
    """調色類 filter 支援 timeline enable=，可以直接當時間塊。"""
    assert classify_filter({
        "id": "color-01-vivid", "family": "color", "needs_face": False,
        "retime": False, "vf": "eq=saturation=1.28:contrast=1.06",
    }) == "direct"


def test_frame_blending_is_direct_not_retime():
    """tblend/tmix/lagfun 是 frame blending，不改變時長，且支援 timeline。"""
    for vf in ("tblend=all_mode=average", "tmix=frames=4:weights='1 1 1 1'", "lagfun=decay=0.92"):
        assert classify_filter({
            "id": "x", "family": "rhythm", "needs_face": False, "retime": False, "vf": vf,
        }) == "direct"


def test_crop_or_scale_needs_overlay():
    """crop/scale 不支援 timeline enable=，得靠 split+overlay 繞道。"""
    assert classify_filter({
        "id": "rhythm-11-shake-hard", "family": "rhythm", "needs_face": False, "retime": False,
        "vf": "crop=iw-60:ih-60:'30':'30',scale=1920:1080",
    }) == "overlay"


def test_retime_is_excluded():
    """會改變時長 → 破壞 program_duration = Σ(srcEnd - srcStart) 這條硬不變量。"""
    assert classify_filter({
        "id": "rhythm-02-slow-half", "family": "rhythm", "needs_face": False,
        "retime": True, "vf": "setpts=2.0*PTS",
    }) == "retime"


def test_face_is_excluded():
    """face 家族的 vf 帶 {fx}{fy}{fw}{fh} 人臉座標佔位符，沒有人臉偵測就填不出來。"""
    assert classify_filter({
        "id": "face-01-bighead", "family": "face", "needs_face": True, "retime": False,
        "vf": "crop={fw}:{fh}:{fx}:{fy},scale=1920:1080",
    }) == "face"


def test_catalog_offers_exactly_58_filters():
    filters = load_filters()
    assert len(filters) == 58
    families = {f.family for f in filters}
    assert families == {"color", "rhythm"}  # face 全數排除


def test_no_retime_or_face_filter_leaks_into_the_catalog():
    for f in load_filters():
        assert "setpts" not in f.vf
        assert "reverse" not in f.vf
        assert "minterpolate" not in f.vf
        assert "{fx}" not in f.vf  # 人臉座標佔位符


def test_every_filter_has_css_and_thumbnail():
    for f in load_filters():
        assert f.css_filter
        assert f.thumbnail_url.startswith("/assets/thumbs/filters/")


def test_overlay_filters_are_flagged():
    """render compiler 要知道哪些得走 split+overlay 繞道。"""
    by_id = {f.id: f for f in load_filters()}
    assert by_id["rhythm-11-shake-hard"].needs_overlay is True
    assert by_id["color-01-vivid"].needs_overlay is False
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_catalog_filters.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'backend.catalog.filters'`

- [ ] **Step 3: 實作 models.py**

```python
# backend/catalog/models.py
"""素材目錄的對外型別。

欄位對齊 web/src/types/index.ts 的 StickerAsset / VfxAsset / FilterAsset /
TextTemplate，另外加上前端 docs/plans/backend-requests.md 要求的 thumbnailUrl。
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class _Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class TextTemplate(_Model):
    id: str
    name: str
    family: str
    color_tag: str  # 暖色 / 冷色 / 螢光 / 黑白
    thumbnail_url: str


class FilterAsset(_Model):
    id: str
    family: str
    name: str
    vf: str  # ffmpeg 濾鏡字串（後端 render 用）
    css_filter: str  # 前端即時預覽的近似
    tint: str  # 前端 AssetThumb 的背景；有縮圖後不需要，留空
    thumbnail_url: str
    needs_overlay: bool  # true = 含 crop/scale，render 時要走 split+overlay


class StickerAsset(_Model):
    id: str
    name: str
    category: str
    image_url: str
    thumbnail_url: str
    source: str  # 授權來源，必須保留


class VfxAsset(_Model):
    id: str
    name: str
    category: str
    thumbnail_url: str
    needs_overlay: bool


class Catalogs(_Model):
    text_templates: list[TextTemplate]
    filters: list[FilterAsset]
    stickers: list[StickerAsset]
    vfx: list[VfxAsset]
```

- [ ] **Step 4: 實作 filters.py**

```python
# backend/catalog/filters.py
"""Clark 的 100 支濾鏡 → 對外的 58 支 FilterAsset。

分類依據（實測 ffmpeg -filters 的 T flag）：

  direct  (48) 純調色，filter 支援 timeline enable= → 可直接當時間塊
  overlay (10) 含 crop/scale（不支援 timeline）→ 需 split+overlay 繞道
  retime  (12) 會改變時長 → 違反 program_duration 硬不變量，不提供
  face    (30) vf 帶人臉座標佔位符，沒有人臉偵測填不出來 → 不提供

注意 tblend / tmix / lagfun 是 frame blending：不改變時長、且支援 timeline，
屬於 direct（鬼影殘留、亮部殘影、拖影軌跡、時間回聲這四支）。
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Literal

from backend.catalog.models import FilterAsset
from backend.catalog.vf_to_css import vf_to_css
from backend.config import get_settings

# 真正會改變時長的 filter。tblend/tmix/lagfun 不在此列。
CHANGES_DURATION = {"setpts", "reverse", "minterpolate", "select", "tpad"}
# 不支援 timeline enable= 的 filter。
NO_TIMELINE = {"crop", "scale"}

_FILTER_NAME = re.compile(r"(?:^|,)\s*([a-z0-9_]+)\s*(?:=|$|,)")

FilterClass = Literal["direct", "overlay", "retime", "face"]


def _filters_used(vf: str) -> set[str]:
    return {m.group(1) for m in _FILTER_NAME.finditer(vf or "")}


def classify_filter(raw: dict) -> FilterClass:
    used = _filters_used(raw.get("vf") or "")
    if raw.get("needs_face"):
        return "face"
    if raw.get("retime") or (used & CHANGES_DURATION):
        return "retime"
    if used & NO_TIMELINE:
        return "overlay"
    return "direct"


@lru_cache
def load_filters() -> tuple[FilterAsset, ...]:
    settings = get_settings()
    raw = json.loads(settings.filter_catalog_path.read_text(encoding="utf-8"))

    out: list[FilterAsset] = []
    for item in raw["filters"]:
        cls = classify_filter(item)
        if cls in ("retime", "face"):
            continue
        out.append(
            FilterAsset(
                id=item["id"],
                family=item["family"],
                name=item["name"],
                vf=item["vf"],
                css_filter=vf_to_css(item["vf"]),
                tint="",  # 前端改用 thumbnailUrl 顯示真圖
                thumbnail_url=f"/assets/thumbs/filters/{item['id']}.jpg",
                needs_overlay=(cls == "overlay"),
            )
        )
    return tuple(out)
```

- [ ] **Step 5: 跑測試確認通過**

Run: `uv run pytest tests/test_catalog_filters.py tests/test_vf_to_css.py -v`
Expected: 9 + 7 = 16 passed（`test_all_clark_filters_produce_valid_css` 現在也會過了）

- [ ] **Step 6: Commit**

```bash
git add backend/catalog/models.py backend/catalog/filters.py tests/test_catalog_filters.py
git commit -m "feat(catalog): expose 58 of dcut's 100 filters

依 ffmpeg timeline enable= 的實測結果分類：48 支可直接當時間塊、10 支需
split+overlay 繞道；12 支 retime（改變時長，違反硬不變量）與 30 支 face
（缺人臉偵測）不提供。"
```

---

### Task 8: Catalog — 花字模板（100 支）

Clark 的 `fx_catalog.json` 沒有前端要的 `colorTag`。從 10 個家族的視覺識別色（`dcut/fxtext.py` 的 `FAMILY_FX_STYLE`）映射出來。

**Files:**
- Create: `backend/catalog/templates.py`
- Create: `tests/test_catalog_templates.py`

**Interfaces:**
- Consumes: `backend.catalog.models.TextTemplate`、`backend.config.get_settings`
- Produces: `load_templates() -> tuple[TextTemplate, ...]`（100 支）、`FAMILY_COLOR_TAG: dict[str, str]`

- [ ] **Step 1: 寫失敗的測試**

```python
# tests/test_catalog_templates.py
from backend.catalog.templates import FAMILY_COLOR_TAG, load_templates

# 前端 web/src/mock/assets.ts 的 TEMPLATE_COLOR_TAGS（去掉「全部」）
FRONTEND_TAGS = {"暖色", "冷色", "螢光", "黑白"}


def test_catalog_offers_all_100_templates():
    assert len(load_templates()) == 100


def test_every_family_has_a_colour_tag():
    families = {t.family for t in load_templates()}
    assert families == set(FAMILY_COLOR_TAG)
    assert len(families) == 10


def test_colour_tags_match_the_frontend_filter_chips():
    """前端的色系篩選只認這四個值，多一個就會篩不到。"""
    assert set(FAMILY_COLOR_TAG.values()) == FRONTEND_TAGS
    for t in load_templates():
        assert t.color_tag in FRONTEND_TAGS


def test_template_ids_match_what_the_frontend_already_mocks():
    """前端 mock 的 18 支 id 是真實的 dcut id，必須全部找得到。"""
    ids = {t.id for t in load_templates()}
    for mocked in (
        "baofxiao-01-slam", "baochong-01-count", "jingxia-01-zoom",
        "jinju-06-typewriter", "ktv-06-ktvball", "biaoti-04-split",
        "ganga-02-crow", "xuannian-03-countdown",
    ):
        assert mocked in ids


def test_every_template_has_a_thumbnail():
    for t in load_templates():
        assert t.thumbnail_url.startswith("/assets/thumbs/templates/")
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_catalog_templates.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: 實作**

```python
# backend/catalog/templates.py
"""Clark 的 100 支花字模板 → TextTemplate。

Clark 的 fx_catalog.json 沒有前端要的 colorTag（暖色/冷色/螢光/黑白）。
這裡從每個家族的視覺識別色映射出來 —— 依據是 dcut/fxtext.py 的
FAMILY_FX_STYLE（fontcolor / bordercolor / shadowcolor）。

一個家族一個 colorTag：同家族的 10 支只有 motion 不同，配色是一致的。
"""
from __future__ import annotations

import json
from functools import lru_cache

from backend.catalog.models import TextTemplate
from backend.config import get_settings

# 依 dcut/fxtext.py FAMILY_FX_STYLE 的 fontcolor 判定。
FAMILY_COLOR_TAG: dict[str, str] = {
    "baofxiao": "暖色",  # 0xFFE14D 亮黃
    "baochong": "螢光",  # 0xFFD76A 金黃，高飽和連擊數字
    "biaoti": "黑白",  # 0xFFFFFF 白字黑邊
    "chaofeng": "冷色",  # 0x7BE8FF 青
    "ganga": "黑白",  # 0xC3C9D6 灰
    "jingxia": "暖色",  # 0xFF5252 紅
    "jinju": "黑白",  # 0xF4E2B8 米白，低飽和
    "ktv": "螢光",  # 白字 + 0xFF2BD0 桃紅邊 + 0x22E0FF 青影，霓虹
    "retie": "暖色",  # 0xFF7A2F 橙
    "xuannian": "冷色",  # 0xEAF2FF 冷白
}


@lru_cache
def load_templates() -> tuple[TextTemplate, ...]:
    settings = get_settings()
    raw = json.loads(settings.fx_catalog_path.read_text(encoding="utf-8"))

    out: list[TextTemplate] = []
    for item in raw["effects"]:
        family = item["family"]
        if family not in FAMILY_COLOR_TAG:
            raise ValueError(
                f"花字模板 {item['id']} 的家族 {family!r} 沒有對應的 colorTag。"
                f"新增家族時必須同步更新 FAMILY_COLOR_TAG。"
            )
        out.append(
            TextTemplate(
                id=item["id"],
                name=item["name"],
                family=family,
                color_tag=FAMILY_COLOR_TAG[family],
                thumbnail_url=f"/assets/thumbs/templates/{item['id']}.gif",
            )
        )
    return tuple(out)
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_catalog_templates.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add backend/catalog/templates.py tests/test_catalog_templates.py
git commit -m "feat(catalog): expose all 100 fancy-text templates

Clark 的 catalog 沒有前端要的 colorTag，從 10 個家族的視覺識別色
（fxtext.py 的 FAMILY_FX_STYLE）映射出來。"
```

---

### Task 9: Catalog — 貼圖（12 支）

Anri 的 12 支 OpenMoji。前端 mock 的 `st-heart` 等 id 作廢，改用實際的素材 id。

**Files:**
- Create: `backend/catalog/stickers.py`
- Create: `tests/test_catalog_stickers.py`

**Interfaces:**
- Consumes: `backend.catalog.models.StickerAsset`、`backend.config.get_settings`
- Produces: `load_stickers() -> tuple[StickerAsset, ...]`（12 支）

- [ ] **Step 1: 寫失敗的測試**

```python
# tests/test_catalog_stickers.py
from backend.catalog.stickers import load_stickers


def test_catalog_offers_12_stickers():
    assert len(load_stickers()) == 12


def test_stickers_carry_their_licence():
    """OpenMoji 是 CC BY-SA 4.0，來源必須保留。"""
    for s in load_stickers():
        assert "OpenMoji" in s.source


def test_sticker_png_is_its_own_thumbnail():
    """618x618 的 PNG 夠小，不需要另外產縮圖。"""
    for s in load_stickers():
        assert s.image_url == s.thumbnail_url
        assert s.image_url.startswith("/assets/stickers/")
        assert s.image_url.endswith(".png")


def test_stickers_are_categorised_for_the_frontend_tabs():
    cats = {s.category for s in load_stickers()}
    assert cats <= {"情緒", "打賞", "氣氛", "指引"}
    assert len(cats) >= 2


def test_known_sticker_is_present():
    by_id = {s.id: s for s in load_stickers()}
    assert "laugh_tears" in by_id
    assert by_id["laugh_tears"].name == "笑哭"
    assert by_id["laugh_tears"].image_url == "/assets/stickers/1F602.png"
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_catalog_stickers.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: 實作**

```python
# backend/catalog/stickers.py
"""Anri 的 12 支 OpenMoji 貼圖 → StickerAsset。

前端 mock 的 id（st-heart、st-gift…）作廢 —— 那些是切版時編的，
沒有對應的素材檔。catalog 由後端提供，前端拿到什麼 id 就用什麼 id。

貼圖 PNG 是 618x618，本身就夠小，直接當縮圖用，不另外產。

分類（category）對應前端貼圖分頁的分組。Anri 的 tags 是給 LLM 挑素材用的
（funny / touching / hype / music / theme），語意不同，這裡另外標。
"""
from __future__ import annotations

import json
from functools import lru_cache

from backend.catalog.models import StickerAsset
from backend.config import get_settings

# 依貼圖語意分到前端的四個分頁分組。
STICKER_CATEGORY: dict[str, str] = {
    "laugh_tears": "情緒",
    "heart": "情緒",
    "sob": "情緒",
    "scream": "情緒",
    "star_struck": "情緒",
    "thinking": "情緒",
    "rocket": "打賞",
    "party": "打賞",
    "clap": "打賞",
    "fire": "氣氛",
    "sparkles": "氣氛",
    "muscle": "氣氛",
}


@lru_cache
def load_stickers() -> tuple[StickerAsset, ...]:
    settings = get_settings()
    index = json.loads((settings.assets_dir / "index.json").read_text(encoding="utf-8"))

    out: list[StickerAsset] = []
    for a in index["assets"]:
        if a["kind"] != "sticker":
            continue
        url = f"/assets/{a['file']}"
        out.append(
            StickerAsset(
                id=a["id"],
                name=a["desc"],
                category=STICKER_CATEGORY.get(a["id"], "氣氛"),
                image_url=url,
                thumbnail_url=url,  # PNG 本身即縮圖
                source=a["source"],
            )
        )
    return tuple(out)
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_catalog_stickers.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add backend/catalog/stickers.py tests/test_catalog_stickers.py
git commit -m "feat(catalog): expose anri's 12 openmoji stickers

前端 mock 的 st-* id 作廢（切版時編的，沒有素材檔）。catalog 由後端提供，
PNG 本身即縮圖。"
```

---

### Task 10: Catalog — 畫面特效（7 支）

前端 mock 了 12 支 vfx，其中 7 支做得出來：4 支從 Clark 的 `rhythm` 家族 remap、3 支用純 ffmpeg filter 自製。另外 5 支（速度線、漏光、粒子、彩帶、閃亮碎片）需要素材疊加，兩邊都沒有，不提供。

**重要**：Clark 的 rhythm vf 寫死 `scale=1920:1080`（他的來源是橫式）。**我們的來源是 1080×1920 直式，必須改**。

**Files:**
- Create: `backend/catalog/vfx.py`
- Create: `tests/test_catalog_vfx.py`

**Interfaces:**
- Consumes: `backend.catalog.models.VfxAsset`
- Produces:
  - `load_vfx() -> tuple[VfxAsset, ...]`（7 支）
  - `vfx_vf(effect_id: str, intensity: float) -> str`（把 intensity 40–150 代入 vf template）

- [ ] **Step 1: 寫失敗的測試**

```python
# tests/test_catalog_vfx.py
import pytest

from backend.catalog.vfx import load_vfx, vfx_vf


def test_catalog_offers_7_effects():
    assert len(load_vfx()) == 7


def test_the_five_unbuildable_effects_are_absent():
    """速度線、漏光、粒子、彩帶、閃亮碎片需要素材疊加，Clark 和 Anri 都沒有。"""
    ids = {v.id for v in load_vfx()}
    for missing in ("vfx-speedline", "vfx-lightleak", "vfx-particle",
                    "vfx-confetti", "vfx-sparkle"):
        assert missing not in ids


def test_intensity_scales_the_shake_amplitude():
    weak = vfx_vf("vfx-shake", 40.0)
    strong = vfx_vf("vfx-shake", 150.0)
    assert weak != strong
    assert "crop=" in weak and "sin(" in weak


def test_vertical_canvas_not_clark_horizontal():
    """Clark 的 rhythm vf 寫死 scale=1920:1080（橫式）。我們的來源是直式。"""
    for eid in ("vfx-shake", "vfx-zoompunch", "vfx-glitch"):
        vf = vfx_vf(eid, 100.0)
        assert "1920:1080" not in vf
        assert "1080:1920" in vf


def test_intensity_is_clamped_to_the_frontend_range():
    """前端的 intensity 是 40..150。超出範圍要夾住，不能讓它算出瘋狂的參數。"""
    assert vfx_vf("vfx-shake", 0.0) == vfx_vf("vfx-shake", 40.0)
    assert vfx_vf("vfx-shake", 999.0) == vfx_vf("vfx-shake", 150.0)


def test_unknown_effect_raises():
    with pytest.raises(KeyError):
        vfx_vf("vfx-does-not-exist", 100.0)


def test_overlay_flag_marks_the_ones_needing_split():
    """含 crop/scale 的 vf 不支援 timeline enable=，render 時要走 split+overlay。"""
    by_id = {v.id: v for v in load_vfx()}
    assert by_id["vfx-shake"].needs_overlay is True       # crop
    assert by_id["vfx-zoompunch"].needs_overlay is True   # scale
    assert by_id["vfx-flash"].needs_overlay is False      # 純 eq
    assert by_id["vfx-pixelate"].needs_overlay is False   # pixelize 支援 timeline


def test_every_effect_has_a_thumbnail():
    for v in load_vfx():
        assert v.thumbnail_url.startswith("/assets/thumbs/vfx/")
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_catalog_vfx.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: 實作**

```python
# backend/catalog/vfx.py
"""7 支畫面特效。

前端 mock 了 12 支，其中：
  4 支從 Clark 的 rhythm 家族 remap（震屏、推鏡衝擊、閃光、故障雜訊）
  3 支用純 ffmpeg filter 自製（光暈、馬賽克、掃描線）
  5 支需要素材疊加，Clark 和 Anri 都沒有 → 不提供
    （速度線、漏光、粒子、彩帶、閃亮碎片）

Clark 的 rhythm vf 寫死 scale=1920:1080（他的來源是橫式側錄畫面）。
我們的來源是 1080x1920 直式，這裡一律改成 1080:1920。

intensity（前端 40..150）代入 vf template 的 {…} 佔位符。
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

from backend.catalog.models import VfxAsset

CANVAS_W, CANVAS_H = 1080, 1920
INTENSITY_MIN, INTENSITY_MAX = 40.0, 150.0


@dataclass(frozen=True)
class _Vfx:
    id: str
    name: str
    category: str
    needs_overlay: bool
    build: Callable[[float], str]  # k = intensity / 100，已夾在 0.4..1.5


def _shake(k: float) -> str:
    amp = round(30 * k)  # intensity 100 → 振幅 30px
    return (
        f"crop=iw-{amp * 2}:ih-{amp * 2}:"
        f"'{amp}+{amp * 0.6:.1f}*sin(2*PI*t*10)':'{amp}+{amp * 0.6:.1f}*cos(2*PI*t*11)',"
        f"scale={CANVAS_W}:{CANVAS_H}"
    )


def _zoompunch(k: float) -> str:
    z = 0.25 * k
    return f"scale='iw*(1+{z:.3f}*min(t\\,1))':-1:eval=frame,crop={CANVAS_W}:{CANVAS_H}"


def _flash(k: float) -> str:
    b = 0.5 * k
    return f"eq=brightness='{b:.3f}*max(0\\,sin(2*PI*t*2))':contrast=1.05"


def _glitch(k: float) -> str:
    amp = round(10 * k)
    noise = round(6 * k)
    return (
        f"crop=iw-{amp * 2}:ih-{amp * 2}:'{amp}+{amp * 0.6:.1f}*sin(2*PI*t*20)':'{amp}',"
        f"scale={CANVAS_W}:{CANVAS_H},noise=alls={noise}:allf=t"
    )


def _bloom(k: float) -> str:
    return f"gblur=sigma={1.5 * k:.2f},eq=brightness={0.06 * k:.3f}:saturation={1 + 0.15 * k:.3f}"


def _pixelate(k: float) -> str:
    n = max(2, round(16 * k))
    return f"pixelize=w={n}:h={n}"


def _scanline(k: float) -> str:
    depth = 0.25 * k
    return (
        f"geq=lum='lum(X,Y)*(1-{depth:.3f}+{depth:.3f}*sin(Y*PI/2))':"
        f"cb='cb(X,Y)':cr='cr(X,Y)'"
    )


_VFX: dict[str, _Vfx] = {
    v.id: v
    for v in (
        _Vfx("vfx-shake", "震屏", "節奏", True, _shake),
        _Vfx("vfx-zoompunch", "推鏡衝擊", "節奏", True, _zoompunch),
        _Vfx("vfx-flash", "閃光", "光效", False, _flash),
        _Vfx("vfx-bloom", "光暈", "光效", False, _bloom),
        _Vfx("vfx-glitch", "故障雜訊", "數位", True, _glitch),
        _Vfx("vfx-pixelate", "馬賽克", "數位", False, _pixelate),
        _Vfx("vfx-scanline", "掃描線", "數位", False, _scanline),
    )
}


def vfx_vf(effect_id: str, intensity: float) -> str:
    """把 intensity（前端 40..150）代入該特效的 vf template。"""
    vfx = _VFX[effect_id]  # 未知 id 直接 KeyError，由呼叫端決定怎麼降級
    clamped = min(max(intensity, INTENSITY_MIN), INTENSITY_MAX)
    return vfx.build(clamped / 100.0)


@lru_cache
def load_vfx() -> tuple[VfxAsset, ...]:
    return tuple(
        VfxAsset(
            id=v.id,
            name=v.name,
            category=v.category,
            thumbnail_url=f"/assets/thumbs/vfx/{v.id}.jpg",
            needs_overlay=v.needs_overlay,
        )
        for v in _VFX.values()
    )
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_catalog_vfx.py -v`
Expected: 8 passed

- [ ] **Step 5: 用 ffmpeg 實測這 7 支 vf 真的能跑**

不能只相信字串組得漂亮 —— ffmpeg 拒收就是拒收。用一段 2 秒的測試訊號跑過每一支：

```bash
for e in vfx-shake vfx-zoompunch vfx-flash vfx-bloom vfx-glitch vfx-pixelate vfx-scanline; do
  vf=$(uv run python -c "from backend.catalog.vfx import vfx_vf; print(vfx_vf('$e', 100))")
  if ffmpeg -v error -f lavfi -i testsrc2=size=1080x1920:rate=30:duration=2 \
       -vf "$vf" -frames:v 30 -f null - 2>/dev/null; then
    echo "✅ $e"
  else
    echo "❌ $e  →  $vf"
    ffmpeg -v error -f lavfi -i testsrc2=size=1080x1920:rate=30:duration=2 \
      -vf "$vf" -frames:v 5 -f null - 2>&1 | head -3
  fi
done
```

Expected: 7 個 ✅。任何一支 ❌ 就修那支的 vf 表達式再跑一次。

- [ ] **Step 6: Commit**

```bash
git add backend/catalog/vfx.py tests/test_catalog_vfx.py
git commit -m "feat(catalog): add 7 screen effects

4 支從 dcut 的 rhythm 家族 remap、3 支用純 ffmpeg filter 自製。Clark 的 vf
寫死 scale=1920:1080（橫式），改成 1080:1920（我們的來源是直式）。
另 5 支（速度線/漏光/粒子/彩帶/閃亮碎片）需素材疊加，兩邊都沒有，不提供。"
```

---

### Task 11: 縮圖產生

濾鏡縮圖 = 一張樣本幀套上 `vf`。特效縮圖同理。花字模板縮圖 = 用 `npx hyperframes` 烤成 GIF（100 支，一次性，會跑很久）。貼圖不用產（PNG 本身就是）。

**Files:**
- Create: `scripts/build_thumbnails.py`

**Interfaces:**
- Produces: `assets/thumbs/filters/*.jpg`（58 張）、`assets/thumbs/vfx/*.jpg`（7 張）、`assets/thumbs/templates/*.gif`（100 張）

- [ ] **Step 1: 寫腳本**

```python
# scripts/build_thumbnails.py
"""產生素材縮圖。

  濾鏡（58）：從來源影片抽一幀當樣本，套上該濾鏡的 vf → JPG
  特效（7）  ：同上，intensity=100
  花字（100）：npx hyperframes 把 HTML 模板烤成 GIF（慢，一次性）
  貼圖（12） ：不用產，OpenMoji 的 PNG 本身就是縮圖

用法：
    uv run python scripts/build_thumbnails.py --sample <某支影片.mp4>
    uv run python scripts/build_thumbnails.py --sample ... --skip-templates
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from backend.catalog.filters import load_filters
from backend.catalog.vfx import load_vfx, vfx_vf
from backend.catalog.templates import load_templates
from backend.config import get_settings

THUMB_W = 240  # 直式 240x427


def _extract_sample_frame(video: Path, out: Path, at: float = 60.0) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-ss", str(at), "-i", str(video),
         "-frames:v", "1", "-vf", f"scale={THUMB_W}:-2", str(out)],
        check=True,
    )


def _apply_vf(sample: Path, vf: str, out: Path) -> bool:
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(sample), "-vf", vf,
         "-frames:v", "1", "-q:v", "3", str(out)],
        capture_output=True,
    )
    return r.returncode == 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=Path, required=True, help="拿來當縮圖底圖的來源影片")
    ap.add_argument("--skip-templates", action="store_true", help="跳過花字模板（很慢）")
    args = ap.parse_args()

    if not args.sample.exists():
        sys.exit(f"❌ 找不到樣本影片：{args.sample}")

    settings = get_settings()
    thumbs = settings.thumbs_dir
    sample = thumbs / "_sample.jpg"
    _extract_sample_frame(args.sample, sample)
    print(f"✅ 樣本幀：{sample}")

    # 濾鏡
    ok = fail = 0
    for f in load_filters():
        # 縮圖是靜態單幀，時間類的表達式（含 t）在單幀上退化成 t=0，可接受
        if _apply_vf(sample, f.vf, thumbs / "filters" / f"{f.id}.jpg"):
            ok += 1
        else:
            fail += 1
            print(f"  ⚠️  濾鏡縮圖失敗：{f.id}  vf={f.vf[:60]}")
    print(f"✅ 濾鏡縮圖：{ok} 成功 / {fail} 失敗")

    # 畫面特效
    ok = fail = 0
    for v in load_vfx():
        if _apply_vf(sample, vfx_vf(v.id, 100.0), thumbs / "vfx" / f"{v.id}.jpg"):
            ok += 1
        else:
            fail += 1
            print(f"  ⚠️  特效縮圖失敗：{v.id}")
    print(f"✅ 特效縮圖：{ok} 成功 / {fail} 失敗")

    # 花字模板（慢）
    if args.skip_templates:
        print("⏭  跳過花字模板縮圖")
        return

    out_dir = thumbs / "templates"
    templates = load_templates()
    ok = fail = 0
    for i, t in enumerate(templates, 1):
        dst = out_dir / f"{t.id}.gif"
        if dst.exists():
            continue
        print(f"  [{i}/{len(templates)}] {t.id}")
        if _render_template_gif(settings.fx_templates_dir / t.id, t.name, dst):
            ok += 1
        else:
            fail += 1
            print(f"  ⚠️  {t.id} 失敗")
    print(f"✅ 花字模板縮圖：{ok} 成功 / {fail} 失敗 → {out_dir}")


if __name__ == "__main__":
    main()
```

花字模板的 render 函式（放在 `main()` 之前）：

```python
def _render_template_gif(template_dir: Path, text: str, out: Path) -> bool:
    """用 hyperframes 把 HTML 模板烤成 GIF 縮圖。

    做法照抄 Clark 的 dcut/fxtext.py:44-58：模板目錄複製到暫存區 → 把 index.html
    裡的 __FX_TEXT__ 佔位符換成實際文字 → npx hyperframes render 出 png sequence
    → ffmpeg 合成。

    兩個地方刻意不照抄：
    1. Clark 用 shell=True 配 list args。那是 Windows-ism —— POSIX 上 shell=True
       只會執行 list[0]（npx）並丟掉其餘參數，在 macOS 上根本跑不起來。這裡不用 shell。
    2. 他輸出 qtrle MOV（成品要 alpha），我們要的是縮圖，直接出 GIF。
    """
    if not template_dir.exists():
        return False

    with tempfile.TemporaryDirectory() as td:
        work = Path(td) / "tpl"
        shutil.copytree(template_dir, work)

        idx = work / "index.html"
        idx.write_text(
            idx.read_text(encoding="utf-8").replace("__FX_TEXT__", html.escape(text)),
            encoding="utf-8",
        )

        frames = work / "frames"
        r = subprocess.run(
            ["npx", "hyperframes", "render", ".", "-q", "draft",
             "--format", "png-sequence", "-o", str(frames)],
            cwd=work, capture_output=True,
        )
        if r.returncode != 0 or not any(frames.glob("*.png")):
            return False

        out.parent.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-framerate", "30",
             "-i", str(frames / "frame_%06d.png"),
             "-filter_complex",
             f"scale={THUMB_W}:-2:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse",
             "-loop", "0", str(out)],
            capture_output=True,
        )
        return r.returncode == 0 and out.exists()
```

import 區也要跟著加：

```python
import html
import shutil
import tempfile
```

- [ ] **Step 2: 先跑濾鏡與特效的縮圖（快）**

```bash
uv run python scripts/build_thumbnails.py \
  --sample "$HOME/langlive-hackathon-data/3654414_video.mp4" \
  --skip-templates
```

Expected:
```
✅ 樣本幀：assets/thumbs/_sample.jpg
✅ 濾鏡縮圖：58 成功 / 0 失敗
✅ 特效縮圖：7 成功 / 0 失敗
```

若有失敗，那支濾鏡的 `vf` 在單幀上跑不動 —— 檢查是不是含 `t` 以外的時間依賴。

- [ ] **Step 3: 目視檢查幾張縮圖**

```bash
open assets/thumbs/filters/color-01-vivid.jpg \
     assets/thumbs/filters/mono-02-invert.jpg \
     assets/thumbs/vfx/vfx-pixelate.jpg
```

三張應該明顯不同（鮮豔／負片／馬賽克）。若三張長一樣，代表 `vf` 沒有真的套上去。

- [ ] **Step 4: 先用一支模板驗證 hyperframes 真的能跑**

100 支要跑很久，先確認這條路通不通：

```bash
uv run python -c "
from pathlib import Path
from scripts.build_thumbnails import _render_template_gif
from backend.config import get_settings
s = get_settings()
ok = _render_template_gif(s.fx_templates_dir / 'baofxiao-01-slam', '測試爆笑', s.thumbs_dir / 'templates' / 'baofxiao-01-slam.gif')
print('✅ 成功' if ok else '❌ 失敗')
"
open assets/thumbs/templates/baofxiao-01-slam.gif
```

Expected: `✅ 成功`，而且開起來是一段黃色大字「測試爆笑」砸落的動畫。

第一次跑 `npx hyperframes` 會下載套件與 Chromium，會慢。若失敗，讀 `Clark-hackathon/dcut/fxtext.py:44-58` 對照他的實際呼叫。

- [ ] **Step 5: 跑完整 100 支**

```bash
time uv run python scripts/build_thumbnails.py \
  --sample "$HOME/langlive-hackathon-data/3654414_video.mp4"
```

每支都要開一次瀏覽器 render，會跑很久（預估數十分鐘）。腳本會跳過已存在的檔案，中斷後可以直接重跑續作。

Expected: `✅ 花字模板縮圖：100 成功 / 0 失敗`

- [ ] **Step 6: Commit**

```bash
git add scripts/build_thumbnails.py
git commit -m "feat(assets): build catalog thumbnails

濾鏡與特效：樣本幀套 vf。花字模板：npx hyperframes 烤成 GIF（一次性）。
貼圖不用產，OpenMoji 的 PNG 本身就是縮圖。"
```

---

### Task 12: `GET /api/catalogs`

把四個目錄組成一個 response，並把 `assets/` 掛成靜態檔（縮圖與貼圖要能被前端載到）。

**Files:**
- Create: `backend/catalog/registry.py`
- Create: `backend/api/routes/catalogs.py`
- Modify: `backend/api/app.py`
- Create: `tests/test_api_catalogs.py`

**Interfaces:**
- Consumes: `load_templates()`、`load_filters()`、`load_stickers()`、`load_vfx()`、`backend.catalog.models.Catalogs`
- Produces: `backend.catalog.registry.all_catalogs() -> Catalogs`、`GET /api/catalogs`

- [ ] **Step 1: 寫失敗的測試**

```python
# tests/test_api_catalogs.py
def test_catalogs_endpoint_returns_all_four(client):
    resp = client.get("/api/catalogs")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"textTemplates", "filters", "stickers", "vfx"}


def test_catalogs_counts(client):
    body = client.get("/api/catalogs").json()
    assert len(body["textTemplates"]) == 100
    assert len(body["filters"]) == 58
    assert len(body["stickers"]) == 12
    assert len(body["vfx"]) == 7


def test_catalog_json_is_camel_case(client):
    """前端型別是契約基準，欄位名不對就接不上。"""
    body = client.get("/api/catalogs").json()
    assert "colorTag" in body["textTemplates"][0]
    assert "thumbnailUrl" in body["textTemplates"][0]
    assert "cssFilter" in body["filters"][0]
    assert "needsOverlay" in body["filters"][0]
    assert "imageUrl" in body["stickers"][0]


def test_filter_carries_both_ffmpeg_and_css(client):
    body = client.get("/api/catalogs").json()
    f = next(x for x in body["filters"] if x["id"] == "color-01-vivid")
    assert f["vf"].startswith("eq=")       # 後端 render 用
    assert "saturate(" in f["cssFilter"]   # 前端即時預覽用


def test_static_assets_are_served(client):
    """縮圖與貼圖必須真的載得到，否則前端還是灰方塊。"""
    resp = client.get("/assets/stickers/1F602.png")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_api_catalogs.py -v`
Expected: FAIL — 404（endpoint 不存在）

- [ ] **Step 3: 實作 registry 與 route**

```python
# backend/catalog/registry.py
"""四個素材目錄的統一入口。"""
from __future__ import annotations

from backend.catalog.filters import load_filters
from backend.catalog.models import Catalogs
from backend.catalog.stickers import load_stickers
from backend.catalog.templates import load_templates
from backend.catalog.vfx import load_vfx


def all_catalogs() -> Catalogs:
    return Catalogs(
        text_templates=list(load_templates()),
        filters=list(load_filters()),
        stickers=list(load_stickers()),
        vfx=list(load_vfx()),
    )
```

```python
# backend/api/routes/catalogs.py
from fastapi import APIRouter

from backend.catalog.models import Catalogs
from backend.catalog.registry import all_catalogs

router = APIRouter(prefix="/api", tags=["catalogs"])


@router.get("/catalogs", response_model=Catalogs, response_model_by_alias=True)
def get_catalogs() -> Catalogs:
    """剪輯台的四個素材目錄。前端用它取代 web/src/mock/assets.ts。"""
    return all_catalogs()
```

```python
# backend/api/app.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.api.routes import catalogs
from backend.config import get_settings


def create_app() -> FastAPI:
    app = FastAPI(title="PRISM Backend", version="0.3.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],  # vite dev server
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(catalogs.router)

    settings = get_settings()
    settings.assets_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/assets", StaticFiles(directory=settings.assets_dir), name="assets")

    return app


app = create_app()
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_api_catalogs.py -v`
Expected: 5 passed

- [ ] **Step 5: 手動起服務，用瀏覽器看一眼真的縮圖**

```bash
uv run uvicorn backend.api.app:app --port 8000 &
sleep 2
curl -s localhost:8000/api/catalogs | python3 -c "
import json,sys
d=json.load(sys.stdin)
for k,v in d.items():
    print(f'{k:15s} {len(v):3d} 筆   例：{v[0][\"id\"]}')
"
open http://localhost:8000/assets/thumbs/filters/color-01-vivid.jpg
```

Expected:
```
textTemplates   100 筆   例：baofxiao-01-slam
filters          58 筆   例：color-01-vivid
stickers         12 筆   例：laugh_tears
vfx               7 筆   例：vfx-shake
```
瀏覽器要看得到一張套了「鮮豔」濾鏡的直式縮圖。

- [ ] **Step 6: Commit**

```bash
git add backend/catalog/registry.py backend/api tests/test_api_catalogs.py
git commit -m "feat(api): add GET /api/catalogs

四個素材目錄一次給前端，含 thumbnailUrl。assets/ 掛成靜態檔，
縮圖與貼圖直接載得到。前端可以拿掉 web/src/mock/assets.ts 了。"
```

---

### Task 13: OpenAPI 契約匯出

舊的 `contracts/openapi/prism-backend-v1.json`（batch / job / variant / SSE）整份作廢，重新匯出。契約測試防止 API 改了但契約沒更新。

**Files:**
- Delete: `scripts/export-openapi.py`、`scripts/export_openapi.py`（舊的兩份，重複）
- Delete: `contracts/fixtures/*.json`（舊 fixture，都是 batch/job 模型）
- Create: `scripts/export_openapi.py`
- Modify: `contracts/openapi/prism-backend-v1.json`（整份取代）
- Create: `tests/test_contract_export.py`
- Modify: `CONTRIBUTING.md`（更新契約段落）

**Interfaces:**
- Produces: `scripts/export_openapi.py`（CLI：`python scripts/export_openapi.py <out.json>`）

- [ ] **Step 1: 先刪掉舊契約、舊 fixture 與重複的匯出腳本**

**這一步必須在寫新腳本之前做** —— 舊的兩支腳本裡有一支就叫 `scripts/export_openapi.py`，
順序反了會把新寫的檔案刪掉。

```bash
git rm -q scripts/export-openapi.py scripts/export_openapi.py 2>/dev/null || true
git rm -q -r contracts/fixtures 2>/dev/null || true
touch scripts/__init__.py   # 讓 tests 能 import scripts.export_openapi
```

- [ ] **Step 2: 寫匯出腳本**

```python
# scripts/export_openapi.py
"""匯出 OpenAPI 契約。

CONTRIBUTING.md 要求 contract-first：改了 API schema 或 route 之後，
必須重新匯出契約並提交。輸出必須是 deterministic 的（排序 + 固定縮排），
否則契約測試每次都會 diff。

用法：
    uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from backend.api.app import create_app


def export() -> str:
    schema = create_app().openapi()
    return json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("用法：python scripts/export_openapi.py <輸出路徑>")
    out = Path(sys.argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(export(), encoding="utf-8")
    print(f"✅ 契約已匯出：{out}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 3: 寫契約測試**

```python
# tests/test_contract_export.py
import json
from pathlib import Path

import pytest

from scripts.export_openapi import export

CONTRACT = Path(__file__).parent.parent / "contracts" / "openapi" / "prism-backend-v1.json"


def test_contract_is_up_to_date():
    """API 改了但契約沒重新匯出 → 這個測試會擋下來。

    修法：uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json
    """
    assert CONTRACT.read_text(encoding="utf-8") == export(), (
        "契約過期了。跑："
        "uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json"
    )


def test_contract_has_the_catalogs_endpoint():
    schema = json.loads(CONTRACT.read_text(encoding="utf-8"))
    assert "/api/catalogs" in schema["paths"]


def test_contract_has_no_legacy_batch_or_job_models():
    """舊契約的 batch/job/variant/SSE 模型全數作廢，不得殘留。"""
    raw = CONTRACT.read_text(encoding="utf-8")
    for legacy in ("GenerationBatch", "VariantJob", "AnalysisRun", "resync_required"):
        assert legacy not in raw
```

- [ ] **Step 4: 匯出契約（整份取代舊的）**

```bash
uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json
```

Expected: `✅ 契約已匯出：contracts/openapi/prism-backend-v1.json`

- [ ] **Step 5: 跑測試確認通過**

Run: `uv run pytest tests/test_contract_export.py -v`
Expected: 3 passed

- [ ] **Step 6: 更新 CONTRIBUTING.md 的契約段落**

把「Foundation 的正式契約與 Partner mock 固定放在」那一段的指令改成：

```bash
uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json
uv run pytest tests/test_contract_export.py -v
```

並刪掉 `contracts/fixtures/*.json` 的引用（fixture 已隨舊模型一併移除）。

- [ ] **Step 7: 跑全部測試**

Run: `uv run pytest -v`
Expected: 全數通過（約 45 個測試）

- [ ] **Step 8: Commit**

```bash
git add -A
git commit -m "feat(contracts): replace the openapi contract

舊契約（batch/job/variant/SSE）整份作廢 —— 那是舊後端單方面匯出的，
從未與前端對齊。新契約以前端型別為基礎，目前涵蓋 GET /api/catalogs。"
```

---

## 完成後前端要做的事（不在本計畫範圍）

Phase 1 完成後，前端可以：

1. 刪掉 `web/src/mock/assets.ts`
2. 改打 `GET http://localhost:8000/api/catalogs`
3. 把 `AssetThumb` 的灰色方塊換成 `<img src={asset.thumbnailUrl}>`

前端型別需要新增的欄位（**都是新增，不是修改**，所以不算 breaking）：
- 四個 Asset 型別加 `thumbnailUrl: string`
- `FilterAsset` / `VfxAsset` 加 `needsOverlay: boolean`（render 用，前端可忽略）
- `StickerAsset` 加 `imageUrl: string`、`source: string`

前端會發現的差異（設計文件 §8.1 已列）：
- 貼圖 id 從 `st-heart` 變成 `heart`（mock 的 id 是切版時編的，沒有素材檔）
- 濾鏡從 10 支變成 58 支，family 只有 `color` 和 `rhythm`（`mono` / `beauty` 沒有對應素材）
- 畫面特效從 12 支變成 7 支（5 支需要素材疊加，兩邊都沒有）
- 花字模板從 18 支變成 100 支

## Phase 2 預告（另立計畫）

分析管線：上傳 → Kibana CSV 解析（Task 2 已保留 parser）→ ASR → 訊號 → LLM 選段 → 產出多軌 `Clip`。屆時會用到本計畫建立的 `domain/clip.py`、`domain/timeline.py` 與 `catalog/`。
