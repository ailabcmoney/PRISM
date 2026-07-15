import { useRef, useState } from "react";
import type { Selection, TextItem, TextStyle } from "../../../../types";
import { SUBTITLE_PRESETS } from "../../state/editorReducer";
import type { EditorAction } from "../../state/editorReducer";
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
  const inputRef = useRef<HTMLInputElement>(null);
  const [range, setRange] = useState<{ start: number; end: number } | null>(null);
  const sel: Selection = { trackId, itemId: item.id };

  function captureRange() {
    const el = inputRef.current;
    if (!el || el.selectionStart == null || el.selectionEnd == null) return;
    const start = el.selectionStart;
    const end = el.selectionEnd;
    setRange(end > start ? { start, end } : null);
  }

  /** Apply a style patch: to the selected range as a span, or to the whole item if nothing selected. */
  function apply(patch: Partial<TextStyle>) {
    if (range) {
      dispatch({ type: "addSpan", sel, span: { start: range.start, length: range.end - range.start, style: patch } });
    } else {
      dispatch({ type: "setTextStyle", sel, patch });
    }
  }

  return (
    <>
      <div className={styles.section}>
        <div className={styles.sectionTitle}>樣式預覽</div>
        <div
          className={styles.stylePreview}
          style={{
            color: item.style.color,
            fontWeight: item.style.bold ? 700 : 400,
            fontStyle: item.style.italic ? "italic" : "normal",
            textDecoration: item.style.strikethrough ? "line-through" : undefined,
            WebkitTextStroke: item.style.strokeWidth > 0 ? `${item.style.strokeWidth}px ${item.style.strokeColor}` : undefined,
            background: item.style.background ?? undefined,
          }}
        >
          {item.text || "範例文字"}
        </div>
      </div>

      <div className={styles.section}>
        <div className={styles.sectionTitle}>文字（選取要套樣式的字，或直接編輯）</div>
        <input
          ref={inputRef}
          className={styles.textInput}
          type="text"
          value={item.text}
          onChange={(e) => dispatch({ type: "setTextContent", sel, text: e.target.value })}
          onSelect={captureRange}
          onKeyUp={captureRange}
          onMouseUp={captureRange}
        />
        <div className={styles.hint}>{range ? `已選取第 ${range.start + 1}–${range.end} 字` : "未選取：套用到整句"}</div>
      </div>

      <div className={styles.section}>
        <div className={styles.sectionTitle}>快速格式</div>
        <div className={styles.quickRow}>
          <button type="button" className={styles.quickBtn} onMouseDown={(e) => e.preventDefault()} onClick={() => apply({ bold: !item.style.bold })} style={{ fontWeight: 700 }}>B</button>
          <button type="button" className={styles.quickBtn} onMouseDown={(e) => e.preventDefault()} onClick={() => apply({ italic: !item.style.italic })} style={{ fontStyle: "italic" }}>I</button>
          <button type="button" className={styles.quickBtn} onMouseDown={(e) => e.preventDefault()} onClick={() => apply({ strikethrough: !item.style.strikethrough })} style={{ textDecoration: "line-through" }}>S</button>
        </div>
      </div>

      <div className={styles.section}>
        <div className={styles.sectionTitle}>字幕預設</div>
        <div className={styles.quickRow}>
          {SUBTITLE_PRESETS.map((p) => (
            <button
              key={p.id}
              type="button"
              className={styles.presetBtn}
              title={p.label}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => apply(p.patch)}
              style={{
                color: p.patch.color,
                background: p.patch.background ?? "transparent",
                WebkitTextStroke: p.patch.strokeWidth ? `${p.patch.strokeWidth}px ${p.patch.strokeColor}` : undefined,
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
              className={styles.colorDot}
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
          onClick={() => dispatch({ type: "applyStyleToTrack", trackId, style: item.style })}
        >
          套用到整軌
        </button>
      </div>
    </>
  );
}
