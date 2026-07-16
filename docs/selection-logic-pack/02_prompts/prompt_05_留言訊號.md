# P5 留言訊號清洗 Prompt（log → 乾淨觀眾訊號）

> 這一步大部分可用規則實作（更便宜）；LLM 版適合平台格式不固定時。

## 規則版（建議先用）

1. **解析**：LangLive chat log 的 `msg`/`msg_dirty` 事件＝真實留言（`c.name`, `c.msg`）；
   `join`＝進房（人氣訊號）；`duration`/`relation_pfid_notmatch`＝系統雜訊，丟棄。
   實測真實留言僅佔全事件 ~7%。
2. **對時**：`t_video = utc(log.time) − video.creation_time`；用 2 個口播報時錨點驗證。
3. **Spam 過濾**（去掉後才算密度）：
   - 模板宣傳：`輸入浪.*ID`、`搜尋.*ID`、`送.*專屬禮物`、`拍立得`、`榜前`
   - 問候模板：`主播(晚上|中午)好`
   - 純數字彈幕（888888/666/777）→ 單獨保留為「氣氛訊號」，不算聊天
4. **產出**：
   - `chats`: [{t, user, text}]（乾淨聊天）
   - `spikes`: 30s 分桶 count top10（用乾淨聊天算）
   - `hype`: 888/666/掌聲 emoji 的時刻叢集
   - `join_surges`: 進房速率突增的時刻

## LLM 版 System（格式不固定時）

```
你是直播數據分析師。輸入一批含雜訊的聊天室事件，輸出乾淨的觀眾訊號 JSON。
規則：
1. 判別每則是否為「人打的即時反應」；模板宣傳/系統播報/問候刷屏標為 spam。
2. 對「人打的反應」分類：laugh(笑)/awe(驚)/love(愛)/request(點播要求)/
   callout(叫人做事)/other。
3. 找出「主持人可能會唸出來」的留言：具體、有梗、有帳號辨識度的短句。
4. 專名拼法收集：把留言中出現 ≥2 次的人名/歌名/物名列出（供 ASR 校正）。
只輸出 JSON：
{ "chats": [{t, user, text, kind}], "spam_ratio": 0.4,
  "spikes": [{t_bucket, count, sample_texts}],
  "readable_candidates": [{t, user, text}],
  "proper_nouns": [{"name": "棗泥", "count": 12}] }
```

## 使用注意
- **尖峰會騙人**：抽獎/開榜時段的密度暴增是活動造成，不是內容好笑——
  對照逐字稿確認該時段在講什麼再採用。
- 主持人讀留言的偵測：拿 `readable_candidates` 與逐字稿做子字串比對，
  命中＝雙向互動高光（P1 的黃金結構 c）。
