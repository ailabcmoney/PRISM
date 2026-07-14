import { useState } from "react";
import type { TextStyle } from "../../../types";
import { DEFAULT_TEXT_STYLE } from "../state/editorReducer";
import { findItem } from "../state/derive";
import { TemplatePicker } from "./TemplatePicker";
import { TextStyleFields } from "./TextStyleFields";
import type { TabProps } from "./InspectorPanel";
import { primarySelection } from "./InspectorPanel";
import styles from "./InspectorPanel.module.css";

/** 樣式分頁: fancy-word templates plus the full TextStyle form for the currently selected text item. */
export function StyleTab({ clip, selection, playhead, dispatch, addTextItem }: TabProps) {
  const [newText, setNewText] = useState("新文字");
  // Style picked before the item exists — only overrides, so this stays a Partial<TextStyle>
  // and addTextItem passes it straight through to the reducer's DEFAULT_TEXT_STYLE merge (see
  // editorReducer's addItem). The controls below render it merged with the defaults so every
  // field always has a concrete value to show.
  const [newStyle, setNewStyle] = useState<Partial<TextStyle>>({});

  const sel = primarySelection(selection);
  const item = sel ? findItem(clip, sel) : undefined;
  const textItem = item && item.kind === "text" ? item : undefined;

  if (!sel || !textItem) {
    const previewStyle: TextStyle = { ...DEFAULT_TEXT_STYLE, ...newStyle };
    const patchNewStyle = (patch: Partial<TextStyle>) => setNewStyle((s) => ({ ...s, ...patch }));

    return (
      <>
        <div className={styles.section}>
          <div className={styles.sectionTitle}>新增文字</div>
          <input
            className={styles.textInput}
            type="text"
            value={newText}
            onChange={(e) => setNewText(e.target.value)}
          />
          <div className={styles.empty}>還沒有選取文字，先在下面挑好花字模板與樣式再新增，或到「逐字稿」分頁選取既有文字來調整樣式。</div>
        </div>

        <TemplatePicker
          templateId={previewStyle.templateId}
          onChange={(templateId) => patchNewStyle({ templateId })}
        />

        <TextStyleFields style={previewStyle} onChange={patchNewStyle} />

        <div className={styles.section}>
          <button
            type="button"
            className={styles.applyBtn}
            onClick={() => {
              addTextItem(newText.trim() || "新文字", playhead, newStyle);
              setNewText("新文字");
              setNewStyle({});
            }}
          >
            新增到目前播放頭
          </button>
        </div>
      </>
    );
  }

  const style = textItem.style;
  const patchStyle = (patch: Partial<TextStyle>) => dispatch({ type: "setTextStyle", sel, patch });

  return (
    <>
      <TemplatePicker templateId={style.templateId} onChange={(templateId) => patchStyle({ templateId })} />

      <TextStyleFields style={style} onChange={patchStyle} />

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
