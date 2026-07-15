# PRISM 成品品質優化（第二輪）設計：ASR 準度、標題爆版、對話留白

**日期：** 2026-07-15
**分支：** `feat/render-quality-2`（off `chore/drop-emoji-stickers`）

## 目標

看完成品後回報的三個品質問題，三者互相獨立、可各自驗收：

1. **逐字稿錯誤率高** — 字幕常常辨識錯字。
2. **上方特效字（花字標題）爆版** — 長標題衝出模板框。
3. **對話留白太多** — clip 內部大量無聲/乾等；感覺沒有切成多段再接。

（第一輪的「貼圖太大」因 12 個 emoji 已捨棄而暫擱。）

---

## 修法 1：ASR 換 medium + beam search

**根因**：`backend/asr/whisper.py` 用 `small` 模型 + `int8` + `beam_size=1`（greedy）—— 速度優先，準度犧牲在這。

**修法**：`FasterWhisperASR.__init__` 預設 `model_size="medium"`；`transcribe` 的 `beam_size=1 → 5`。其餘（language=zh、initial_prompt 繁體、vad_filter、word_timestamps）不變。

- 逐字稿有 sidecar 快取（依影片內容 sha256），首轉較久（CPU 約慢 4–6×），之後命中免轉。
- **無測試綁定 model_size**（測試都用 `transcript_sample.json` 快取或 `FakeLLM`），故無測試影響。
- demo 前若要看新準度，需刪掉舊快取重轉（`.local/data/transcripts/<hash>.json`）。

## 修法 2：標題長度上限（花字不爆版）

**根因**：花字模板文字是 `font-size:132px; white-space:nowrap`（固定字級、不換行），長標題直接溢出。Director 目前允許「不超過 30 字」，實際常產出 20+ 字。

**修法（兩層）**：
1. **Director prompt**（`backend/llm/agents/director.py`）：把 title 指示從「不超過 30 字」改成「**≤ 14 字、punchy、像標題卡不像句子**」（兩處：主 system 與 REGEN system）。
2. **硬截斷（保險）**（`backend/planning/to_clip.py`）：標題 TextItem 的 text 截到 `TITLE_MAX_CHARS = 14` 全形字，超過去尾加「…」。只截**花字 overlay 的文字**；`clip.title`（UI/檔名用）保留完整。

- 花字失敗降級的 ASS Title 已於第一輪加了斷行，長標題在該路徑會自動換行；本修法主要救花字（HyperFrames）路徑。

## 修法 3：chat-aware 去留白 pass

**根因**：Director 只做句子邊界的粗切（1~2 大段），段落**內部**每句之間的停頓/乾等全留著。**pipeline 沒有任何 deterministic 去靜音步驟**。

**關鍵洞察**：逐字稿用 `vad_filter=True` 轉錄，靜音不產生逐字稿句子 → **句子之間的空檔精準等於無聲段**。但**不是所有無聲都該切**——主播在看/回聊天室時會沉默，那是有內容的沉默。用 `chat_reaction_strength()`（回 0–1，區間聊天密度/全場密度）判斷。

**演算法**（新模組 `backend/planning/tighten.py`）：

```
tighten_ranges(plan_segments, transcript, events, duration_sec) -> list[(start, end)]:
  對每個 Director 區間 [S, E]:
    spoken = [(seg.start, seg.end) for 逐字稿句子 overlap [S,E]]（夾到 [S,E]）
    若 spoken 為空 → 原樣保留 [S,E]（沒逐字稿可依據，保守）
    每句加 padding：[max(S, a-PAD), min(E, b+PAD)]
    由左到右合併：相鄰兩塊之間的空檔 gap
        若 gap ≤ SILENCE_GAP（0.8s）→ 合併（本來就連續）
        否則 gap 是留白 → 看 chat：
            chat_reaction_strength(events, dur, gap起, gap迄) ≥ CHAT_KEEP(0.5)
                → 合併（聊天在動 = 有內容的沉默，保留）
            否則 → 不合併（切開、丟掉這段乾等）
  回傳所有保留的 [start, end] 塊
```

**接線**：`analyse()` 把 `events` 傳給 `plan_to_clip`；`plan_to_clip` 先跑 `tighten_ranges` 得到細化的來源區間，再建 `VideoSegment`。

**轉場處理**：去留白產生的切點是「同一鏡頭內拿掉停頓」→ 用**硬切**（`transition_out=None`），不加淡入淡出（每幾秒一次 fade 會很鬧）。只有**原本 Director 區間之間**的場景邊界才保留既有的淡入淡出。

**常數（可調）**：`SILENCE_GAP=0.8`、`PAD=0.15`、`CHAT_KEEP=0.5`。

**降級**：無 log → events 空 → `chat_reaction_strength` 恆 0 → 所有 > 門檻的空檔都切（純去靜音）。某區間無逐字稿句子 → 原樣保留。

**相容性**：segments 本來就是剪接單位，`build_spans` / 字幕時間換算（`source_to_program`）吃任意段數；去留白只是把段數變多、成品變短，下游全部照舊。字幕會自然對齊（被剪掉的靜音本來就沒有字幕句子）。

---

## 動到的檔案

```
backend/asr/whisper.py            改：model_size medium + beam_size 5
backend/llm/agents/director.py    改：title 指示 → ≤14 字 punchy（兩處）
backend/planning/to_clip.py       改：標題硬截斷 + 呼叫 tighten_ranges（接 events）
backend/planning/tighten.py       新：chat-aware 去留白
backend/pipeline.py               改：analyse() 把 events 傳進 plan_to_clip
tests/test_tighten.py             新：去留白（含 chat-active 保留 / chat-quiet 切）
tests/test_to_clip.py             改：標題截斷 + 去留白後段數
tests/test_pipeline_e2e.py        改：確認 events 有接進 plan_to_clip
```

## 非目標

- 逐字稿的繁簡轉換／領域詞校正（只換模型，不做後處理字典）。
- 用 LLM 做去留白（deterministic 就夠、且可靠）。
- 標題自動換行塞進花字模板（改用長度上限）。
- 前端變更。

## 風險與限制

- **ASR 首轉變慢**（CPU medium+beam5，8 分鐘影片可能數分鐘）——有快取、只付一次。
- **去留白過度切碎**：門檻太低會把正常語句間的呼吸也切掉 → 用 `SILENCE_GAP=0.8` + `PAD=0.15` 保守起步，看成品調。
- **chat 對齊**：`chat_reaction_strength` 用的是 log 對齊後的 `at_ms`；log 對齊不準會誤判，但只影響「保留 vs 切」的邊界個案，不會壞片。
- **標題截斷**：14 字可能截掉語意 → Director prompt 先要求短標題，硬截斷只是保險。
