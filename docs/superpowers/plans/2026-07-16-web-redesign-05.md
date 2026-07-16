# web-redesign-05 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 花字模板前後端一致渲染(契約帶 per-family 真實配色)、輸出頁四項(icon/文案/內嵌預覽/發布 mock modal)、編輯完成鈕改文案、Twemoji 貼圖正式接入。

**Architecture:** 前後端同倉。花字改為後端 `TextTemplate` 契約帶出 per-family `fontColor/strokeColor/strokeWidth/shadowColor`(值校對自 `assets/fx/<id>/index.html`),前端讀契約渲染。貼圖以 Twemoji(CC BY 4.0)72×72 PNG 進 `assets/stickers/`,`stickers.py` 分類、`/api/assets` 提供、前端預覽畫真圖。發布為純前端 mock。

**Tech Stack:** React 18 + TS + Vite + CSS Modules;FastAPI + pydantic。無新增 npm 套件。

**Spec:** `docs/superpowers/specs/2026-07-16-web-redesign-05-design.md`

## Global Constraints

- 回覆繁中,技術名詞英文;**程式碼註解一律英文**。
- **本輪授權直接改 `backend/`**(花字 models/templates、貼圖 stickers);不走需求單。
- 不新增 npm 套件。Twemoji 素材為 CC BY 4.0(需 attribution 檔)。
- 無 lint/test。驗證 = `cd web && npx tsc --noEmit` + 後端 catalog 以 `uv run python -c ...` 直接呼叫驗證(免起 server/DB)+ 瀏覽器實看。宣稱完成前實看畫面。
- 前端 camelCase 對齊後端 `to_camel` alias。
- Conventional Commits,英文描述。分支 `feat/web-redesign-05`(已建立)。

## 前置(使用者):copywriter `.env`

#2b 的本機 copywriter 500 由使用者在 repo 根建 `.env` 解決(非本計畫任務,不改 code)。格式:
```
OPENAI_BASE_URL=https://xlab-test.cmoney.tw/litellm/v1
OPENAI_API_KEY=<LiteLLM virtual key>
OPENAI_MODEL=gpt-5.4
```

## 參考資料:花字 per-family 樣式(校對自真實 fx CSS)

| family | fontColor | strokeColor | strokeWidth(預覽) | shadowColor |
|---|---|---|---|---|
| baofxiao | #ffd400 | #111111 | 6 | #ff3b30 |
| baochong | #ffd23f | #1a0d00 | 6 | #ff2d1a |
| biaoti | #3fe6ff | #0c0a20 | 5 | #ff3d8b |
| chaofeng | #ffe14d | #2b2620 | 3 | null |
| ganga | #c7ced6 | #232a33 | 3 | null |
| jingxia | #ff2318 | #0a0a0a | 6 | null |
| jinju | #ffc83d | #0a0a0a | 2 | null |
| ktv | #00e0ff | #071426 | 6 | null |
| retie | #ffffff | #140a04 | 6 | #ff2d0f |
| xuannian | #ffcf3f | #06090f | 6 | null |

## 參考資料:Twemoji 貼圖清單(24 個)

檔名用 id(`assets/stickers/<id>.png`),抓自 `https://cdn.jsdelivr.net/gh/jdecked/twemoji@latest/assets/72x72/<codepoint>.png`。前 12 個 id 已在 `stickers.py` 的 `STICKER_CATEGORY`(免改);後 12 個要新增分類。

| id | codepoint | category | desc | 分類已存在? |
|---|---|---|---|---|
| laugh_tears | 1f602 | 情緒 | 笑哭 | ✓ |
| heart | 2764 | 情緒 | 愛心 | ✓ |
| sob | 1f62d | 情緒 | 大哭 | ✓ |
| scream | 1f631 | 情緒 | 驚嚇 | ✓ |
| star_struck | 1f929 | 情緒 | 星星眼 | ✓ |
| thinking | 1f914 | 情緒 | 思考 | ✓ |
| rocket | 1f680 | 打賞 | 火箭 | ✓ |
| party | 1f389 | 打賞 | 派對 | ✓ |
| clap | 1f44f | 打賞 | 拍手 | ✓ |
| fire | 1f525 | 氣氛 | 火 | ✓ |
| sparkles | 2728 | 氣氛 | 閃亮 | ✓ |
| muscle | 1f4aa | 氣氛 | 加油 | ✓ |
| heart_eyes | 1f60d | 情緒 | 愛心眼 | 新增 |
| thumbs_up | 1f44d | 情緒 | 讚 | 新增 |
| gift | 1f381 | 打賞 | 禮物 | 新增 |
| gem | 1f48e | 打賞 | 鑽石 | 新增 |
| crown | 1f451 | 打賞 | 皇冠 | 新增 |
| money | 1f4b0 | 打賞 | 金錢 | 新增 |
| hundred | 1f4af | 氣氛 | 一百分 | 新增 |
| star | 2b50 | 氣氛 | 星星 | 新增 |
| point_right | 1f449 | 指引 | 指向右 | 新增 |
| point_down | 1f447 | 指引 | 指向下 | 新增 |
| exclamation | 2757 | 指引 | 驚嘆號 | 新增 |
| question | 2753 | 指引 | 問號 | 新增 |

---

### Task 1: 編輯完成鈕改文案 (#3)

**Files:**
- Modify: `web/src/pages/Editor/TopBar.tsx:22`
- Modify: `web/src/pages/SimpleEditor/SimpleEditorPage.tsx:56`

- [ ] **Step 1: 專業版鈕文案**

`web/src/pages/Editor/TopBar.tsx`,把:
```tsx
          完成 · 輸出 9:16 ›
```
改為:
```tsx
          編輯完成 · 發布 ›
```

- [ ] **Step 2: 簡易版鈕文案**

`web/src/pages/SimpleEditor/SimpleEditorPage.tsx`,把:
```tsx
          完成 · 輸出 9:16 ›
```
改為:
```tsx
          編輯完成 · 發布 ›
```

- [ ] **Step 3: tsc**

Run: `cd web && npx tsc --noEmit` → exit 0。

- [ ] **Step 4: 瀏覽器實看**

兩編輯器右上鈕顯示「編輯完成 · 發布 ›」,點擊仍導到輸出頁。

- [ ] **Step 5: Commit**
```bash
git add web/src/pages/Editor/TopBar.tsx web/src/pages/SimpleEditor/SimpleEditorPage.tsx
git commit -m "feat(web): rename editor done button to 編輯完成·發布"
```

---

### Task 2: 輸出頁 FB / IG icon (#2a)

**Files:**
- Modify: `web/src/pages/Export/ExportPage.tsx`(PLATFORMS 內 instagram / facebook 的 icon)

- [ ] **Step 1: 換 Instagram icon**

`web/src/pages/Export/ExportPage.tsx` 的 instagram `icon`,把整個 `<svg>...</svg>` 換成(較標準的相機輪廓,圓角方框 + 鏡頭 + 閃燈點):
```tsx
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        <rect x="2.5" y="2.5" width="19" height="19" rx="5.5" />
        <circle cx="12" cy="12" r="4.2" />
        <circle cx="17.2" cy="6.8" r="1.1" fill="currentColor" stroke="none" />
      </svg>
```

- [ ] **Step 2: 換 Facebook icon**

同檔 facebook `icon`,換成標準「f」字形(封閉輪廓):
```tsx
      <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden>
        <path d="M15.4 8.4h-2V7c0-.7.2-1.1 1.2-1.1h1.7V3.2C15.9 3.1 15 3 14 3c-2.2 0-3.6 1.3-3.6 3.7v1.7H8.3V11h2.1v8.8h2.9V11h2.1z" />
      </svg>
```

- [ ] **Step 3: tsc**

Run: `cd web && npx tsc --noEmit` → exit 0。

- [ ] **Step 4: 瀏覽器實看**

輸出頁「發布平台」的 IG/FB icon 呈正常品牌輪廓(非先前怪異線條)。

- [ ] **Step 5: Commit**
```bash
git add web/src/pages/Export/ExportPage.tsx
git commit -m "feat(web): fix Instagram/Facebook platform icons on export page"
```

---

### Task 3: 花字模板 per-family 配色(前後端一致) (#1)

**Files:**
- Modify: `contracts/openapi/prism-backend-v1.json`(TextTemplate schema)
- Modify: `backend/catalog/models.py`(TextTemplate)
- Modify: `backend/catalog/templates.py`(per-family 樣式 + load_templates)
- Modify: `web/src/types/api.ts`(TextTemplate)
- Modify: `web/src/pages/Editor/PreviewStage.tsx`(刪 FAMILY_STYLE、改讀契約)

**Interfaces:**
- Produces: `TextTemplate` 多 `fontColor: string`、`strokeColor: string`、`strokeWidth: number`、`shadowColor: string | null`。

- [ ] **Step 1: 後端 model 加欄位**

`backend/catalog/models.py` 的 `TextTemplate`,在 `thumbnail_url` 後加:
```python
    font_color: str
    stroke_color: str
    stroke_width: int
    shadow_color: str | None = None
```

- [ ] **Step 2: 後端 per-family 樣式 + 填入**

`backend/catalog/templates.py`,在 `FAMILY_COLOR_TAG` 之後加入 per-family 樣式(值見上表),並於 `load_templates()` 填入。加:
```python
# Per-family renderable style for the frontend preview, calibrated from each family's real
# fx CSS (assets/fx/<family>-01/index.html): main text color, ink stroke, and (some families)
# a colored drop shadow. strokeWidth is tuned for the 1080-space preview font, not the raw fx px.
FAMILY_STYLE: dict[str, dict] = {
    "baofxiao": {"font_color": "#ffd400", "stroke_color": "#111111", "stroke_width": 6, "shadow_color": "#ff3b30"},
    "baochong": {"font_color": "#ffd23f", "stroke_color": "#1a0d00", "stroke_width": 6, "shadow_color": "#ff2d1a"},
    "biaoti": {"font_color": "#3fe6ff", "stroke_color": "#0c0a20", "stroke_width": 5, "shadow_color": "#ff3d8b"},
    "chaofeng": {"font_color": "#ffe14d", "stroke_color": "#2b2620", "stroke_width": 3, "shadow_color": None},
    "ganga": {"font_color": "#c7ced6", "stroke_color": "#232a33", "stroke_width": 3, "shadow_color": None},
    "jingxia": {"font_color": "#ff2318", "stroke_color": "#0a0a0a", "stroke_width": 6, "shadow_color": None},
    "jinju": {"font_color": "#ffc83d", "stroke_color": "#0a0a0a", "stroke_width": 2, "shadow_color": None},
    "ktv": {"font_color": "#00e0ff", "stroke_color": "#071426", "stroke_width": 6, "shadow_color": None},
    "retie": {"font_color": "#ffffff", "stroke_color": "#140a04", "stroke_width": 6, "shadow_color": "#ff2d0f"},
    "xuannian": {"font_color": "#ffcf3f", "stroke_color": "#06090f", "stroke_width": 6, "shadow_color": None},
}
```
`load_templates()` 的 `TextTemplate(...)` 建構加入:
```python
                font_color=FAMILY_STYLE[family]["font_color"],
                stroke_color=FAMILY_STYLE[family]["stroke_color"],
                stroke_width=FAMILY_STYLE[family]["stroke_width"],
                shadow_color=FAMILY_STYLE[family]["shadow_color"],
```
(family 一定在 `FAMILY_COLOR_TAG` 才會走到這,`FAMILY_STYLE` 家族相同,安全。)

- [ ] **Step 3: 後端直接驗證(免 server/DB)**

Run: `cd /Users/anri_hsuan/WorkProject/git/Temp/PRISM && uv run python -c "from backend.catalog.templates import load_templates; t=load_templates()[0]; print(t.model_dump(by_alias=True))"`
Expected: 印出的 dict 含 `fontColor`、`strokeColor`、`strokeWidth`、`shadowColor`(camelCase alias)。

- [ ] **Step 4: openapi 契約加欄位**

`contracts/openapi/prism-backend-v1.json` 的 `TextTemplate` schema(properties + required),加 `fontColor`(string)、`strokeColor`(string)、`strokeWidth`(integer)、`shadowColor`(anyOf string/null)。前三者列入 required,`shadowColor` 不列。

- [ ] **Step 5: 前端型別加欄位**

`web/src/types/api.ts` 的 `TextTemplate`,在 `thumbnailUrl?` 後加:
```ts
  fontColor: string;
  strokeColor: string;
  strokeWidth: number;
  shadowColor: string | null;
```

- [ ] **Step 6: 前端改讀契約、刪硬編**

`web/src/pages/Editor/PreviewStage.tsx`:刪除 `FAMILY_STYLE` 常數(約 42-53 行);把套用處(約 300-301 行)由:
```tsx
              const famStyle = template ? FAMILY_STYLE[template.family] : undefined;
              const baseStyle: TextStyle = { ...item.style, ...(famStyle ?? {}) };
```
改為(讀契約欄位;shadow 以簡單 textShadow 呈現):
```tsx
              const baseStyle: TextStyle = template
                ? {
                    ...item.style,
                    color: template.fontColor,
                    strokeColor: template.strokeColor,
                    strokeWidth: template.strokeWidth,
                  }
                : item.style;
```
並在文字 block 的 inline style `textShadow` 處(約 304 行,目前 `item.style.shadow ? "0 2px 10px rgba(0,0,0,.7)" : undefined`)改為兼顧 template 陰影:
```tsx
                    textShadow: template?.shadowColor
                      ? `3px 3px 0 ${template.shadowColor}`
                      : item.style.shadow
                        ? "0 2px 10px rgba(0,0,0,.7)"
                        : undefined,
```
(`template` 變數已於該 map 內以 `findTemplate(item.style.templateId)` 取得。)

- [ ] **Step 7: tsc**

Run: `cd web && npx tsc --noEmit` → exit 0。

- [ ] **Step 8: 瀏覽器實看**

編輯器選文字 → 樣式 → 花字,套不同家族(baofxiao 黃、jingxia 紅、ktv 青、retie 白…),預覽配色/描邊隨家族不同且與真實 fx 一致方向。(需後端跑起來供 `/api/catalogs` 帶新欄位——執行階段以本機 backend 或已含此變更的環境驗。)

- [ ] **Step 9: Commit**
```bash
git add contracts/openapi/prism-backend-v1.json backend/catalog/models.py backend/catalog/templates.py web/src/types/api.ts web/src/pages/Editor/PreviewStage.tsx
git commit -m "feat: drive fancy-text template colors from the contract (per-family, real fx CSS)"
```

---

### Task 4: 輸出頁左側成品內嵌播放 (#2c)

**Files:**
- Modify: `web/src/pages/Export/ExportPage.tsx`
- Modify: `web/src/pages/Export/ExportPage.module.css`(如需)

- [ ] **Step 1: import videoUrl**

`web/src/pages/Export/ExportPage.tsx` 的 import,把 `getJSON` 那行改成一併帶 `videoUrl`:
```tsx
import { getJSON, videoUrl } from "../../lib/api";
```

- [ ] **Step 2: 左側改成內嵌成品 video**

同檔 `ExportView` 的 `.stageWrap`,把:
```tsx
          <div className={styles.stageWrap}>
            <PreviewStage clip={clip} playhead={0} className={styles.stage} />
            {rendering && (
```
改為(可即時播放的成品 video,取代靜態單格;渲染中遮罩保留):
```tsx
          <div className={styles.stageWrap}>
            <video className={styles.stage} src={videoUrl(clip.id)} controls playsInline />
            {rendering && (
```
若 `PreviewStage` 已無其他使用,移除其 import。

- [ ] **Step 3: 確認 .stage 樣式適用 video**

檢查 `ExportPage.module.css` 的 `.stage`,確保對 `<video>` 也是 9:16 直式貼合(比照 `Preview.module.css` 的 `.renderedFrame`:`aspect-ratio: 9/16; max-height:...; width:auto; object-fit:contain;`)。若原 `.stage` 只為 PreviewStage 設計,調整為對 video 也正確(9:16、不溢出)。

- [ ] **Step 4: tsc**

Run: `cd web && npx tsc --noEmit` → exit 0。

- [ ] **Step 5: 瀏覽器實看**

輸出頁左側顯示成品影片、可按播放即時預覽(9:16、不爆版);「輸出並下載」仍運作。

- [ ] **Step 6: Commit**
```bash
git add web/src/pages/Export/ExportPage.tsx web/src/pages/Export/ExportPage.module.css
git commit -m "feat(web): inline-play the rendered clip on the export page preview"
```

---

### Task 5: 發布 mock 流程 + 成功 modal (#2d)

**Files:**
- Create: `web/src/pages/Export/PublishSuccessModal.tsx`
- Create: `web/src/pages/Export/PublishSuccessModal.module.css`
- Modify: `web/src/pages/Export/ExportPage.tsx`

**Interfaces:**
- Consumes: `PLATFORMS`(id/label/icon)、`platforms: string[]` state。

- [ ] **Step 1: 建立 PublishSuccessModal 元件**

`web/src/pages/Export/PublishSuccessModal.tsx`(portal modal,顯示勾選平台 icon + 查看文章 + 關閉):
```tsx
import { createPortal } from "react-dom";
import type { ReactNode } from "react";
import styles from "./PublishSuccessModal.module.css";

type Platform = { id: string; label: string; icon: ReactNode };

type Props = {
  platforms: Platform[]; // the selected platforms
  onClose: () => void;
};

/** Mock "published" confirmation: shows which platforms it went to plus a placeholder
 * "view post" action. No backend publish exists — this is a demo flow. */
export function PublishSuccessModal({ platforms, onClose }: Props) {
  return createPortal(
    <div className={styles.overlay} onClick={onClose}>
      <div className={styles.card} onClick={(e) => e.stopPropagation()}>
        <div className={styles.check} aria-hidden>
          <svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M20 6L9 17l-5-5" />
          </svg>
        </div>
        <div className={styles.title}>發布成功</div>
        <div className={styles.subtitle}>已發布到</div>
        <div className={styles.platforms}>
          {platforms.map((p) => (
            <span key={p.id} className={styles.platformIcon} title={p.label}>{p.icon}</span>
          ))}
        </div>
        <a className={styles.viewBtn} href="#" onClick={(e) => e.preventDefault()}>查看文章</a>
        <button type="button" className={styles.closeBtn} onClick={onClose}>關閉</button>
      </div>
    </div>,
    document.body,
  );
}
```

- [ ] **Step 2: modal 樣式**

`web/src/pages/Export/PublishSuccessModal.module.css`(沿用專案 token,深色卡片置中):
```css
.overlay { position: fixed; inset: 0; z-index: 50; display: grid; place-items: center; background: rgba(0,0,0,.66); backdrop-filter: blur(3px); }
.card { width: min(360px, 90vw); background: var(--panel); border: 1px solid var(--line); border-radius: 16px; padding: 26px 24px; display: flex; flex-direction: column; align-items: center; gap: 10px; box-shadow: 0 30px 80px -20px #000; }
.check { width: 54px; height: 54px; border-radius: 50%; display: grid; place-items: center; background: var(--accent-18); color: var(--accent); }
.title { font-size: 18px; font-weight: 800; color: var(--text); }
.subtitle { font-size: 12.5px; color: var(--text-3); }
.platforms { display: flex; gap: 12px; color: var(--text); margin: 4px 0 6px; }
.platformIcon { display: inline-flex; }
.viewBtn { width: 100%; text-align: center; background: var(--accent); color: var(--accent-on); border-radius: 10px; padding: 11px; font-size: 14px; font-weight: 700; text-decoration: none; }
.closeBtn { background: none; border: none; color: var(--text-3); font-size: 12.5px; cursor: pointer; padding: 4px; }
```

- [ ] **Step 3: ExportPage 接發布流程**

`web/src/pages/Export/ExportPage.tsx`:import 元件:
```tsx
import { PublishSuccessModal } from "./PublishSuccessModal";
```
`ExportView` 內加 state(在 `platforms` state 之後):
```tsx
  const [publishState, setPublishState] = useState<"idle" | "publishing" | "done">("idle");

  function onPublish() {
    if (!platforms.length || publishState === "publishing") return;
    setPublishState("publishing");
    // Mock publish: run a short animation, then show the success modal (no backend publish exists).
    window.setTimeout(() => setPublishState("done"), 3500);
  }
```
把原本的 disabled 佔位鈕:
```tsx
          {/* TODO(SP4): publish — no backend; button is a placeholder */}
          <button type="button" className={styles.primaryBtn} disabled>發布（後端尚未提供）</button>
```
改為(勾了平台才可點;發布中跑動畫;完成彈 modal):
```tsx
          <button
            type="button"
            className={styles.primaryBtn}
            disabled={!platforms.length || publishState === "publishing"}
            onClick={onPublish}
          >
            {publishState === "publishing" ? <span className={styles.spinner} /> : null}
            {publishState === "publishing" ? "發布中…" : "發布"}
          </button>
        </section>
      </div>
      {publishState === "done" && (
        <PublishSuccessModal
          platforms={PLATFORMS.filter((p) => platforms.includes(p.id))}
          onClose={() => setPublishState("idle")}
        />
      )}
```
(注意:原 `</section>` 與 `</div>` 結構要保留;modal 放在 `.body` 外、`.page` 內。實作時對照現有 JSX 結尾收合。)

- [ ] **Step 4: tsc**

Run: `cd web && npx tsc --noEmit` → exit 0。

- [ ] **Step 5: 瀏覽器實看**

輸出頁:未勾平台時發布鈕 disabled;勾 IG+YouTube → 點發布 → 跑 ~3.5s 動畫 → 彈「發布成功」modal,顯示 IG/YouTube icon + 查看文章鈕;關閉回到頁面。

- [ ] **Step 6: Commit**
```bash
git add web/src/pages/Export/PublishSuccessModal.tsx web/src/pages/Export/PublishSuccessModal.module.css web/src/pages/Export/ExportPage.tsx
git commit -m "feat(web): mock publish flow with success modal on export page"
```

---

### Task 6: Twemoji 貼圖正式接入 (#4)

**Files:**
- Create: `assets/stickers/<id>.png` × 24 + `assets/stickers/LICENSE`
- Modify: `assets/index.json`
- Modify: `backend/catalog/stickers.py`(STICKER_CATEGORY 加 12 個新 id)
- Modify: `web/src/pages/Editor/PreviewStage.tsx`(貼圖預覽畫真圖)

- [ ] **Step 1: 抓 Twemoji PNG**

依上表抓 24 個 PNG(存成 `assets/stickers/<id>.png`):
```bash
cd /Users/anri_hsuan/WorkProject/git/Temp/PRISM
mkdir -p assets/stickers
while read -r id cp; do
  curl -sS -L -o "assets/stickers/$id.png" "https://cdn.jsdelivr.net/gh/jdecked/twemoji@latest/assets/72x72/$cp.png"
done <<'EOF'
laugh_tears 1f602
heart 2764
sob 1f62d
scream 1f631
star_struck 1f929
thinking 1f914
rocket 1f680
party 1f389
clap 1f44f
fire 1f525
sparkles 2728
muscle 1f4aa
heart_eyes 1f60d
thumbs_up 1f44d
gift 1f381
gem 1f48e
crown 1f451
money 1f4b0
hundred 1f4af
star 2b50
point_right 1f449
point_down 1f447
exclamation 2757
question 2753
EOF
ls assets/stickers/ | wc -l   # expect 24 png
```
驗證每檔 > 0 bytes、為 PNG:`file assets/stickers/*.png | grep -c "PNG image"`(expect 24)。

- [ ] **Step 2: attribution LICENSE**

`assets/stickers/LICENSE`:
```
Sticker emoji graphics are from Twemoji (https://github.com/jdecked/twemoji),
copyright Twitter, Inc and other contributors, licensed under CC BY 4.0
(https://creativecommons.org/licenses/by/4.0/).
```

- [ ] **Step 3: index.json 加 24 條 sticker**

`assets/index.json` 的 `assets` 陣列(font 條目之後)加入 24 個 sticker 條目,格式:
```json
    { "id": "heart", "kind": "sticker", "file": "stickers/heart.png", "tags": [], "desc": "愛心", "source": "Twemoji CC BY 4.0" }
```
（其餘 23 個比照上表 id/desc；`file` 一律 `stickers/<id>.png`、`source` 一律 `Twemoji CC BY 4.0`。）

- [ ] **Step 4: 後端 STICKER_CATEGORY 加新 id**

`backend/catalog/stickers.py` 的 `STICKER_CATEGORY` dict 加入 12 個新 id:
```python
    "heart_eyes": "情緒",
    "thumbs_up": "情緒",
    "gift": "打賞",
    "gem": "打賞",
    "crown": "打賞",
    "money": "打賞",
    "hundred": "氣氛",
    "star": "氣氛",
    "point_right": "指引",
    "point_down": "指引",
    "exclamation": "指引",
    "question": "指引",
```

- [ ] **Step 5: 後端直接驗證(免 server/DB)**

Run: `cd /Users/anri_hsuan/WorkProject/git/Temp/PRISM && uv run python -c "from backend.catalog.stickers import load_stickers; s=load_stickers(); print(len(s), s[0].model_dump(by_alias=True))"`
Expected: 印出 `24` 與含 `imageUrl`/`thumbnailUrl`(`/api/assets/stickers/xxx.png`)、`category` 的 dict。

- [ ] **Step 6: 前端預覽畫真圖**

`web/src/pages/Editor/PreviewStage.tsx` 的 sticker 渲染(約 360 行),把:
```tsx
                  <AssetThumb label={findSticker(item.assetId)?.name ?? item.assetId} selected={selected} />
```
改為(有真圖畫 `<img>`,否則 fallback glyph):
```tsx
                  {findSticker(item.assetId)?.imageUrl ? (
                    <img
                      className={styles.stickerImg}
                      src={findSticker(item.assetId)!.imageUrl}
                      alt={findSticker(item.assetId)?.name ?? item.assetId}
                      draggable={false}
                    />
                  ) : (
                    <AssetThumb label={findSticker(item.assetId)?.name ?? item.assetId} selected={selected} />
                  )}
```
在 `PreviewStage.module.css` 加:
```css
.stickerImg { width: 100%; height: 100%; object-fit: contain; display: block; pointer-events: none; }
```
（`StickerAsset.imageUrl` 已於契約存在;`selected` 樣式若靠 AssetThumb,可保留外層 wrapper 的 selected class 不變。）

- [ ] **Step 7: tsc**

Run: `cd web && npx tsc --noEmit` → exit 0。

- [ ] **Step 8: 瀏覽器實看**

編輯器貼圖分頁顯示 24 個 Twemoji 縮圖(分 情緒/打賞/氣氛/指引);拖一個到預覽,預覽顯示**真圖**(非 glyph)。

- [ ] **Step 9: Commit**
```bash
git add assets/stickers assets/index.json backend/catalog/stickers.py web/src/pages/Editor/PreviewStage.tsx web/src/pages/Editor/PreviewStage.module.css
git commit -m "feat: wire Twemoji sticker assets end-to-end (assets, catalog, preview)"
```

---

## Self-Review

**1. Spec coverage:**
- #1 花字 → Task 3 ✅
- #2a icon → Task 2;#2b copywriter → 前置 .env(非任務)✅;#2c 內嵌播放 → Task 4;#2d 發布 modal → Task 5 ✅
- #3 完成鈕 → Task 1 ✅
- #4 貼圖 → Task 6 ✅

**2. Placeholder scan:** 花字色值、Twemoji 清單皆具體;無 TBD。Task 5 Step 3 的 JSX 收合以「對照現有結構」描述(因原檔結尾需就地對齊),非佔位。

**3. Type consistency:** `TextTemplate` 新欄位(fontColor/strokeColor/strokeWidth/shadowColor)後端 snake_case + `to_camel` → 前端 camelCase 一致;`StickerAsset.imageUrl` 契約既有。後端直接驗證步驟(Step 3/5)用 `model_dump(by_alias=True)` 確認 camelCase。

**風險備註:**
- 花字/貼圖端到端驗證需後端跑起來供 `/api/catalogs`;計畫用「直接呼叫 catalog 函式」驗後端輸出(免 DB),瀏覽器全鏈驗證需本機 backend 或含此變更的部署。
- Twemoji 72×72 PNG 用於 render 會略放大偏軟(可接受;成片 sticker 為小型疊加)。
- copywriter 需使用者建 `.env` 才會生成真文案(否則 500,屬既有後端 eager-init 行為,本輪依決策不改 code)。
