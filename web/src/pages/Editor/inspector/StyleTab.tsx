import { useState } from "react";
import type { TextStyle } from "../../../types";
import { TEXT_TEMPLATES, TEMPLATE_COLOR_TAGS } from "../../../mock";
import { Select } from "../../../components/Select";
import { SearchInput } from "../../../components/SearchInput";
import { AssetThumb } from "../../../components/AssetThumb";
import { findItem } from "../state/derive";
import type { TabProps } from "./InspectorPanel";
import { primarySelection } from "./InspectorPanel";
import styles from "./InspectorPanel.module.css";

const FONT_OPTIONS = [
  { value: "Noto Sans TC", label: "Noto Sans TC" },
  { value: "Noto Serif TC", label: "Noto Serif TC" },
  { value: "Microsoft JhengHei", label: "微軟正黑體" },
  { value: "PingFang TC", label: "蘋方" },
  { value: "system-ui", label: "系統預設" },
];

const ALIGN_OPTIONS = [
  { value: "left", label: "靠左" },
  { value: "center", label: "置中" },
  { value: "right", label: "靠右" },
];

/** 樣式分頁: fancy-word templates plus the full TextStyle form for the currently selected text item. */
export function StyleTab({ clip, selection, playhead, dispatch, addTextItem }: TabProps) {
  const [search, setSearch] = useState("");
  const [colorTag, setColorTag] = useState(TEMPLATE_COLOR_TAGS[0]);
  const [newText, setNewText] = useState("新文字");

  const sel = primarySelection(selection);
  const item = sel ? findItem(clip, sel) : undefined;
  const textItem = item && item.kind === "text" ? item : undefined;

  if (!sel || !textItem) {
    return (
      <div className={styles.section}>
        <div className={styles.sectionTitle}>新增文字</div>
        <input
          className={styles.textInput}
          type="text"
          value={newText}
          onChange={(e) => setNewText(e.target.value)}
        />
        <button
          type="button"
          className={styles.applyBtn}
          onClick={() => addTextItem(newText.trim() || "新文字", playhead)}
        >
          新增到目前播放頭
        </button>
        <div className={styles.empty}>還沒有選取文字，先在這裡新增一段，或到「逐字稿」分頁選取既有文字來調整樣式。</div>
      </div>
    );
  }

  const style = textItem.style;
  const patchStyle = (patch: Partial<TextStyle>) => dispatch({ type: "setTextStyle", sel, patch });

  const templates = TEXT_TEMPLATES.filter(
    (t) => (colorTag === "全部" || t.colorTag === colorTag) && (!search || t.name.includes(search)),
  );

  return (
    <>
      <div className={styles.section}>
        <div className={styles.sectionTitle}>花字模板</div>
        <SearchInput value={search} onChange={setSearch} placeholder="搜尋模板" />
        <div className={styles.chips}>
          {TEMPLATE_COLOR_TAGS.map((tag) => (
            <button
              key={tag}
              type="button"
              className={`${styles.chip} ${colorTag === tag ? styles.on : ""}`}
              onClick={() => setColorTag(tag)}
            >
              {tag}
            </button>
          ))}
        </div>
        <div className={styles.grid}>
          <button type="button" className={styles.gridItem} onClick={() => patchStyle({ templateId: null })}>
            <AssetThumb label="無模板" selected={style.templateId === null} />
          </button>
          {templates.map((t) => (
            <button
              key={t.id}
              type="button"
              className={styles.gridItem}
              onClick={() => patchStyle({ templateId: t.id })}
            >
              <AssetThumb label={t.name} selected={style.templateId === t.id} />
            </button>
          ))}
        </div>
        {templates.length === 0 && <div className={styles.empty}>沒有符合的模板</div>}
      </div>

      <div className={styles.section}>
        <div className={styles.sectionTitle}>文字樣式</div>

        <div className={styles.field}>
          <span className={styles.fieldLabel}>字型</span>
          <div className={styles.fieldControl}>
            <Select value={style.fontFamily} options={FONT_OPTIONS} onChange={(v) => patchStyle({ fontFamily: v })} />
          </div>
        </div>

        <div className={styles.fieldRow}>
          <div className={styles.field}>
            <span className={styles.fieldLabel}>字級</span>
            <input
              className={styles.numInput}
              type="number"
              value={style.fontSize}
              onChange={(e) => patchStyle({ fontSize: Number(e.target.value) })}
            />
          </div>
          <div className={styles.field}>
            <span className={styles.fieldLabel}>顏色</span>
            <input
              className={styles.colorInput}
              type="color"
              value={style.color}
              onChange={(e) => patchStyle({ color: e.target.value })}
            />
          </div>
        </div>

        <div className={styles.fieldRow}>
          <div className={styles.field}>
            <span className={styles.fieldLabel}>描邊</span>
            <input
              className={styles.numInput}
              type="number"
              min={0}
              value={style.strokeWidth}
              onChange={(e) => patchStyle({ strokeWidth: Number(e.target.value) })}
            />
          </div>
          <div className={styles.field}>
            <span className={styles.fieldLabel}>描邊色</span>
            <input
              className={styles.colorInput}
              type="color"
              value={style.strokeColor}
              onChange={(e) => patchStyle({ strokeColor: e.target.value })}
            />
          </div>
        </div>

        <label className={styles.checkboxField}>
          <input type="checkbox" checked={style.shadow} onChange={(e) => patchStyle({ shadow: e.target.checked })} />
          <span>陰影</span>
        </label>

        <div className={styles.field}>
          <span className={styles.fieldLabel}>對齊</span>
          <div className={styles.fieldControl}>
            <Select
              value={style.align}
              options={ALIGN_OPTIONS}
              onChange={(v) => patchStyle({ align: v as TextStyle["align"] })}
            />
          </div>
        </div>

        <div className={styles.field}>
          <span className={styles.fieldLabel}>大小</span>
          <input
            className={styles.numInput}
            type="number"
            min={40}
            max={150}
            value={style.scale}
            onChange={(e) => patchStyle({ scale: Number(e.target.value) })}
          />
        </div>
      </div>

      <div className={styles.section}>
        <div className={styles.sectionTitle}>位置</div>
        <div className={styles.sliderField}>
          <div className={styles.sliderHead}>
            <span>水平 x</span>
            <b>{textItem.x}</b>
          </div>
          <input
            type="range"
            min={0}
            max={100}
            value={textItem.x}
            onChange={(e) => dispatch({ type: "setTextPosition", sel, x: Number(e.target.value), y: textItem.y })}
          />
        </div>
        <div className={styles.sliderField}>
          <div className={styles.sliderHead}>
            <span>垂直 y</span>
            <b>{textItem.y}</b>
          </div>
          <input
            type="range"
            min={0}
            max={100}
            value={textItem.y}
            onChange={(e) => dispatch({ type: "setTextPosition", sel, x: textItem.x, y: Number(e.target.value) })}
          />
        </div>
      </div>

      <div className={styles.section}>
        <button
          type="button"
          className={styles.applyBtn}
          onClick={() => dispatch({ type: "applyStyleToTrack", trackId: sel.trackId, style })}
        >
          套用到整軌
        </button>
      </div>
    </>
  );
}
