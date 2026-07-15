import { useState } from "react";
import type { Selection, TextItem, TextStyle } from "../../../../types";
import { SUBTITLE_PRESETS } from "../../state/editorReducer";
import type { EditorAction } from "../../state/editorReducer";
import { StyleHeader } from "./StyleHeader";
import styles from "../InspectorPanel.module.css";

const COLORS = ["#ffffff", "#000000", "#ff5a5f", "#ffcf33", "#5be0a0", "#57d9ff", "#a855f7", "#ff8fb8"];

type Props = {
  trackId: string;
  item: TextItem;
  dispatch: (a: EditorAction) => void;
};

/** 快速 sub-tab: quick formatting. Applies to the selected character range (a span) when the
 * text box has a selection, otherwise to the whole item. */
export function QuickStyle({ trackId, item, dispatch }: Props) {
  const [range, setRange] = useState<{ start: number; end: number } | null>(null);
  const sel: Selection = { trackId, itemId: item.id };

  /** Apply a style patch: to the selected range as a span, or to the whole item if nothing selected. */
  function apply(patch: Partial<TextStyle>) {
    if (range) {
      dispatch({ type: "addSpan", sel, span: { start: range.start, length: range.end - range.start, style: patch } });
    } else {
      dispatch({ type: "setTextStyle", sel, patch });
    }
  }

  // A preset is "applied" when every field in its patch already matches the item's style — used to
  // mark the active preset selected, matching the professional editor's style pickers.
  const presetActive = (patch: Partial<TextStyle>) =>
    (Object.keys(patch) as (keyof TextStyle)[]).every((k) => item.style[k] === patch[k]);

  return (
    <>
      <StyleHeader trackId={trackId} item={item} dispatch={dispatch} onRangeChange={setRange} />

      <div className={styles.section}>
        <div className={styles.sectionTitle}>快速格式</div>
        <div className={styles.quickRow}>
          <button type="button" className={`${styles.quickBtn} ${item.style.bold ? styles.on : ""}`} onMouseDown={(e) => e.preventDefault()} onClick={() => apply({ bold: !item.style.bold })} style={{ fontWeight: 700 }}>B</button>
          <button type="button" className={`${styles.quickBtn} ${item.style.italic ? styles.on : ""}`} onMouseDown={(e) => e.preventDefault()} onClick={() => apply({ italic: !item.style.italic })} style={{ fontStyle: "italic" }}>I</button>
          <button type="button" className={`${styles.quickBtn} ${item.style.strikethrough ? styles.on : ""}`} onMouseDown={(e) => e.preventDefault()} onClick={() => apply({ strikethrough: !item.style.strikethrough })} style={{ textDecoration: "line-through" }}>S</button>
        </div>
      </div>

      <div className={styles.section}>
        <div className={styles.sectionTitle}>字幕預設</div>
        <div className={styles.quickRow}>
          {SUBTITLE_PRESETS.map((p) => (
            <button
              key={p.id}
              type="button"
              className={`${styles.presetBtn} ${presetActive(p.patch) ? styles.on : ""}`}
              title={p.label}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => apply(p.patch)}
              style={{
                color: p.patch.color,
                background: p.patch.background ?? "transparent",
                WebkitTextStroke: p.patch.strokeWidth ? `${p.patch.strokeWidth}px ${p.patch.strokeColor}` : undefined,
                paintOrder: "stroke",
              }}
            >
              A
            </button>
          ))}
        </div>
      </div>

      <div className={styles.section}>
        <div className={styles.sectionTitle}>顏色</div>
        <div className={styles.colorRow}>
          {COLORS.map((c) => (
            <button
              key={c}
              type="button"
              className={`${styles.colorDot} ${item.style.color?.toLowerCase() === c ? styles.on : ""}`}
              style={{ background: c }}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => apply({ color: c })}
              aria-label={c}
            />
          ))}
          <input
            type="color"
            className={styles.colorPicker}
            onChange={(e) => apply({ color: e.target.value })}
            onMouseDown={(e) => e.stopPropagation()}
            title="自訂顏色"
          />
        </div>
      </div>

      <div className={styles.section}>
        <button
          type="button"
          className={styles.applyBtn}
          onClick={() => dispatch({ type: "applyStyleToTrack", trackId, style: item.style, x: item.x, y: item.y })}
        >
          套用到整軌
        </button>
      </div>
    </>
  );
}
