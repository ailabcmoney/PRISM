import { useState } from "react";
import type { TextStyle } from "../../../types";
import { DEFAULT_TEXT_STYLE } from "../state/editorReducer";
import { findItem } from "../state/derive";
import { TemplatePicker } from "./TemplatePicker";
import { TextStyleFields } from "./TextStyleFields";
import { QuickStyle } from "./style/QuickStyle";
import { StyleHeader } from "./style/StyleHeader";
import type { TabProps } from "./InspectorPanel";
import { primarySelection } from "./InspectorPanel";
import styles from "./InspectorPanel.module.css";

type Sub = "quick" | "custom" | "fancy" | "pos";
const SUBS: { id: Sub; label: string }[] = [
  { id: "quick", label: "快速" },
  { id: "custom", label: "自訂" },
  { id: "fancy", label: "花字" },
  { id: "pos", label: "位置" },
];

/** 樣式分頁: four sub-tabs (quick/custom/fancy/position) for the currently selected text item. */
export function StyleTab({ clip, selection, playhead, dispatch, addTextItem }: TabProps) {
  const [sub, setSub] = useState<Sub>("quick");
  const [newText, setNewText] = useState("");
  // Style picked before the item exists — only overrides, so this stays a Partial<TextStyle>
  // and addTextItem passes it straight through to the reducer's DEFAULT_TEXT_STYLE merge (see
  // editorReducer's addItem). The controls below render it merged with the defaults so every
  // field always has a concrete value to show.
  const [newStyle, setNewStyle] = useState<Partial<TextStyle>>({});

  const sel = primarySelection(selection);
  const item = sel ? findItem(clip, sel) : undefined;
  const textItem = item && item.kind === "text" ? item : undefined;

  // Nothing selected: show the add-text entry (pick style, then add at the playhead).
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
            placeholder="新文字"
            onChange={(e) => setNewText(e.target.value)}
          />
        </div>
        <div className={styles.section}>
          <button
            type="button"
            className={styles.applyBtn}
            onClick={() => {
              addTextItem(newText.trim() || "新文字", playhead, newStyle);
              setNewText("");
              setNewStyle({});
            }}
          >
            新增到目前播放頭
          </button>
        </div>
        <TemplatePicker templateId={previewStyle.templateId} onChange={(templateId) => patchNewStyle({ templateId })} />
        <TextStyleFields style={previewStyle} onChange={patchNewStyle} />
      </>
    );
  }

  const trackId = sel.trackId;
  return (
    <>
      <div className={styles.subnav}>
        {SUBS.map((s) => (
          <button
            key={s.id}
            type="button"
            className={`${styles.subTab} ${sub === s.id ? styles.on : ""}`}
            onClick={() => setSub(s.id)}
          >
            {s.label}
          </button>
        ))}
      </div>

      {sub === "quick" && <QuickStyle trackId={trackId} item={textItem} dispatch={dispatch} />}
      {sub === "custom" && (
        <>
          <StyleHeader trackId={trackId} item={textItem} dispatch={dispatch} onRangeChange={() => {}} />
          <TextStyleFields style={textItem.style} onChange={(patch) => dispatch({ type: "setTextStyle", sel, patch })} />
          <div className={styles.section}>
            <button type="button" className={styles.applyBtn} onClick={() => dispatch({ type: "applyStyleToTrack", trackId, style: textItem.style, x: textItem.x, y: textItem.y })}>
              套用到整軌
            </button>
          </div>
        </>
      )}
      {sub === "fancy" && (
        <>
          <StyleHeader trackId={trackId} item={textItem} dispatch={dispatch} onRangeChange={() => {}} />
          <TemplatePicker
            templateId={textItem.style.templateId}
            onChange={(templateId) => dispatch({ type: "setTextStyle", sel, patch: { templateId } })}
          />
          <div className={styles.section}>
            <button type="button" className={styles.applyBtn} onClick={() => dispatch({ type: "applyStyleToTrack", trackId, style: textItem.style, x: textItem.x, y: textItem.y })}>
              套用到整軌
            </button>
          </div>
        </>
      )}
      {sub === "pos" && (
        <div className={styles.section}>
          <div className={styles.sliderField}>
            <div className={styles.sliderHead}><span>水平 x</span><b>{textItem.x}</b></div>
            <input type="range" min={0} max={100} value={textItem.x} onChange={(e) => dispatch({ type: "setTextPosition", sel, x: Number(e.target.value), y: textItem.y })} />
          </div>
          <div className={styles.sliderField}>
            <div className={styles.sliderHead}><span>垂直 y</span><b>{textItem.y}</b></div>
            <input type="range" min={0} max={100} value={textItem.y} onChange={(e) => dispatch({ type: "setTextPosition", sel, x: textItem.x, y: Number(e.target.value) })} />
          </div>
          <button type="button" className={styles.applyBtn} onClick={() => dispatch({ type: "applyStyleToTrack", trackId, style: textItem.style, x: textItem.x, y: textItem.y })}>
            套用到整軌
          </button>
        </div>
      )}
    </>
  );
}
