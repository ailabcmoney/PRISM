import { useRef } from "react";
import type { TextItem } from "../../../../types";
import type { EditorAction } from "../../state/editorReducer";
import styles from "../InspectorPanel.module.css";

type Props = {
  trackId: string;
  item: TextItem;
  dispatch: (a: EditorAction) => void;
  /** Reports the current text-box selection range, or null when nothing is selected. */
  onRangeChange: (range: { start: number; end: number } | null) => void;
};

/**
 * Style preview + editable text box, shared by all 樣式 sub-tabs (quick/custom/fancy) so every
 * sub-tab shows the same "what does this look like" + "edit the text" header.
 */
export function StyleHeader({ trackId, item, dispatch, onRangeChange }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const sel = { trackId, itemId: item.id };

  function captureRange() {
    const el = inputRef.current;
    if (!el || el.selectionStart == null || el.selectionEnd == null) {
      onRangeChange(null);
      return;
    }
    const start = el.selectionStart;
    const end = el.selectionEnd;
    onRangeChange(end > start ? { start, end } : null);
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
            paintOrder: "stroke",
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
      </div>
    </>
  );
}
