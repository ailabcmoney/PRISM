# 機械層參考（錨點解析 / ffmpeg 樣板 / 渲染要點）

> LLM 出 manifest，以下全部是確定性程式。實測環境：ffmpeg 7.x、Python、
> HyperFrames 0.7.x（HTML→MP4 渲染）。

## 1. 文字錨點 → 精確時間

```python
def find(segments, text, approx_t):
    cands = [s for s in segments if text in s["text"]]
    if not cands: raise Retry("anchor not found")      # 退回 LLM 重出
    return min(cands, key=lambda s: abs(s["start"] - approx_t))

start = find(segs, m["start_text"], m["start_t_approx"])["start"] - 0.25   # pad_in
end   = find(segs, m["end_text"],   m["end_t_approx"])["end"]   + 0.35     # pad_out
# end_offset_sec 提供時：end = start_seg.start + end_offset_sec
```

防重疊 clamp（蒙太奇倒跳合法）：
```python
if spans and spans[-1][1] > s and spans[-1][1] < e:   # 只 clamp「向前相鄰重疊」
    s = spans[-1][1]
```

## 2. 多段拼接（單次 ffmpeg，一次編碼）

```
inputs: 每段 -ss {s} -t {d} -i SRC        # 輸入端 seek，快且準
filter:
  [i:v]fps=30,settb=AVTB,format=yuv420p[vi]
  [i:a]aresample=48000[ai]
  影像鏈： [v0][v1]xfade=transition=fade:duration=0.2:offset=O1[x1]; [x1][v2]...
           O_k = O_{k-1} + d_k − 0.2      # 累積 offset
  聲音鏈： [a0][a1]acrossfade=d=0.2[y1]; ...
  結尾：   afade=t=out:st=total−1.0:d=1.0
  總長 = Σd − 0.2×(段數−1)
```
硬切版（不建議成品用）：concat filter `[0:v][0:a][1:v][1:a]...concat=n=N:v=1:a=1`。

## 3. 數位運鏡（zoompan，固定機位救星）

```
[i:v]fps=30,settb=AVTB,zoompan=z='{Z}':x='{X}':y='{Y}':d=1:s=1080x1920:fps=30,format=yuv420p
X = max(0,min(iw-iw/zoom, {fx}*iw-(iw/zoom)/2))     # 可用 zoom 變數
Y = max(0,min(ih-ih/zoom, {fy}*ih-(ih/zoom)/2))
punch  : z = if(lte(on,5), 1+({tz}-1)*on/5, {tz})
pushin : z = min(1+({tz}-1)*on/(NF*0.9), {tz})
pullout: z = max({tz}-({tz}-1)*on/(NF*0.9), 1.001)
pulse  : z = if(lte(on,4), 1+({tz}-1)*on/4, max({tz}-0.10, {tz}-0.005*(on-4)))
panLR  : z = {tz}；X = (iw-iw/zoom)*min(on/(NF*0.95),1)
```
NF=段幀數。畫質：punch 上限 1.3×（1080 源再放大會軟）。

## 4. 名牌條 / 片尾卡（drawtext）

```
名牌條：drawtext=fontfile='C\:/path/NotoSansTC-Black.otf':text='第6名 精華火腿粽'
        :fontsize=52:fontcolor=white:borderw=3:bordercolor=black@0.9
        :box=1:boxcolor=black@0.45:boxborderw=16:x=(w-text_w)/2:y=1660
        :enable='between(t,A,B)'                 # A,B=拼接後累積時間
片尾卡：color=c=0x0b0b10:s=1080x1920:d=4.5 輸入 + drawbox 金線 + 三個 drawtext
        （alpha='if(lt(t,0.45),t/0.45,1)' 分拍淡入），xfade 淡入銜接正片。
```

## 5. SFX 混音（原聲＋事件音效）

```
[1:a]aresample=48000, afade=t=in:st=0:d=0.15, afade=t=out:st=T-0.7:d=0.7 [base]
[k:a]aresample=48000, volume={v}, adelay={ms}|{ms} [sk]
[base][s0][s1]...amix=inputs=N:duration=first:normalize=0
```
- 硬切素材的接點防爆音（無法 crossfade 時）：
  `volume='min(1, min(abs(t-J1),abs(t-J2),...)/0.12)':eval=frame`（接點 ±0.12s 凹到 0）。
- riser 類長音效只取尾段：`atrim=start=D-2.6,asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.4`，
  結尾對準重擊點。
- 實測音量（v2 首版偏大聲被打槍後的定版）：pop .3–.35 / whoosh .26–.30 /
  impact .45–.55 / chime .30 / riser .25 / notification .28。寧小勿大。

## 6. HyperFrames 渲染要點（overlay 包裝層）

- 工作流：talking-head-recut（底片全屏＋card-host overlay＋單一 paused GSAP timeline
  註冊到 `window.__timelines`）。
- 底片先重編碼密集關鍵幀：`-crf 18 -g 30 -keyint_min 30`（否則 seek 凍格）。
- **渲染輸出沒有音軌**（video muted）→ 渲染後 `-map 0:v -map 1:a -c:v copy` 把原音 mux 回。
- 每個 timed 元素：`class="card-host clip"` + data-start/data-duration/data-track-index；
  同軌不得重疊（重疊就分軌）。
- 字型：打包 OTF 用 @font-face url()；系統字型寫 src: local('...') 過 lint。
- 禁漸層字（background-clip:text 會渲染破碎）→ 實色＋粗描邊（paint-order: stroke fill）。
- 只 tween transform/opacity（x/y/scale/rotation）；letterSpacing 等 layout 屬性會抖。
- QA 流程：lint（0 error 才render）→ snapshot 抽 5–8 個時間點人工看圖 → render →
  抽成品幀二次驗證 → 音量 spot check（volumedetect 比對重擊點 vs 前段，應差 >10dB）。

## 7. 已驗證參數速查

| 項目 | 值 |
|------|----|
| 轉場 | xfade/acrossfade 0.2s（預告）；底片縫合 0.25s |
| 子片段 pad | 前 0.25s / 後 0.35s |
| 綜藝成品 | ≤30s；預告 45–60s＋4.5s 尾卡 |
| 花字 | Noto Black、描邊 10px、top(100–400) 或 lower(930–1200) |
| 字幕 | Noto Bold 44–46px、y≈1590、黑底 .6 圓角 |
| MV 濾鏡 | soft-light 暖漸層＋110px 黑邊＋暗角、0.8s 進出 |
| 留言面板 | 左下 660×300、mask 頂部漸隱、單則 76px 行高 |
| 編碼 | libx264 crf20 veryfast、aac 160–192k、faststart |
