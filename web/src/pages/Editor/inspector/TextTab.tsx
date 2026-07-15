import { useRef, useState } from "react";
import type { ReactNode } from "react";
import type { TextItem, TextSpan, TrackItem } from "../../../types";
import { fmtClock } from "../../../lib/format";
import type { TabProps } from "./InspectorPanel";
import { primarySelection } from "./InspectorPanel";
import styles from "./InspectorPanel.module.css";

const isTextItem = (i: TrackItem): i is TextItem => i.kind === "text";

// Preset 重點字 colors — content colors (chosen per span), not UI chrome, so plain hex is fine here.
const HIGHLIGHT_COLORS = ["#ff4757", "#ffa726", "#ffe066", "#2ed573", "#1e90ff", "#a855f7"];

/** Render `text` with its `spans` colored; everything outside a span keeps the default color. */
function renderSpans(text: string, spans: TextSpan[]): ReactNode {
  const sorted = [...spans].sort((a, b) => a.start - b.start);
  const nodes: ReactNode[] = [];
  let cursor = 0;
  sorted.forEach((s, i) => {
    const start = Math.max(cursor, Math.min(s.start, text.length));
    const end = Math.max(start, Math.min(s.start + s.length, text.length));
    if (start > cursor) nodes.push(<span key={`t${i}`}>{text.slice(cursor, start)}</span>);
    if (end > start) nodes.push(
      <span key={`s${i}`} style={{ color: s.style.color }}>
        {text.slice(start, end)}
      </span>,
    );
    cursor = end;
  });
  if (cursor < text.length) nodes.push(<span key="tail">{text.slice(cursor)}</span>);
  return nodes;
}

/**
 * 逐字稿分頁: every text item across every text track, sorted by start. Selecting a row expands
 * the 重點字 (highlight) editor for that item right below it.
 */
export function TextTab({ clip, selection, dispatch, onSelect }: TabProps) {
  const sel = primarySelection(selection);
  const inputRefs = useRef(new Map<string, HTMLInputElement>());
  // The current text-selection range inside the active row's <input>, captured on
  // select/keyup/mouseup because the native selection is lost once the input blurs.
  const [selRange, setSelRange] = useState<{ itemId: string; start: number; end: number } | null>(null);

  const rows = clip.tracks
    .filter((t) => t.kind === "text")
    .flatMap((t) => t.items.filter(isTextItem).map((item) => ({ trackId: t.id, item })))
    .sort((a, b) => a.item.start - b.item.start);

  if (rows.length === 0) {
    return <div className={styles.hint}>這支片段目前沒有文字，把文字素材拖進時間軸的文字軌即可新增。</div>;
  }

  function captureSelection(item: TextItem) {
    const input = inputRefs.current.get(item.id);
    if (!input) return;
    setSelRange({ itemId: item.id, start: input.selectionStart ?? 0, end: input.selectionEnd ?? 0 });
  }

  function applyColor(trackId: string, item: TextItem, color: string) {
    if (!selRange || selRange.itemId !== item.id || selRange.end <= selRange.start) return;
    dispatch({
      type: "addSpan",
      sel: { trackId, itemId: item.id },
      span: { start: selRange.start, length: selRange.end - selRange.start, style: { color } },
    });
  }

  return (
    <div className={styles.textRows}>
      {rows.map(({ trackId, item }) => {
        const isOn = sel?.trackId === trackId && sel?.itemId === item.id;
        return (
          <div key={item.id}>
            <div
              className={`${styles.textRow} ${isOn ? styles.on : ""}`}
              onClick={() => onSelect([{ trackId, itemId: item.id }], false)}
            >
              <span className={styles.timecode}>{fmtClock(item.start)}</span>
              <input
                ref={(el) => {
                  if (el) inputRefs.current.set(item.id, el);
                  else inputRefs.current.delete(item.id);
                }}
                className={styles.textInput}
                type="text"
                value={item.text}
                onChange={(e) =>
                  dispatch({ type: "setTextContent", sel: { trackId, itemId: item.id }, text: e.target.value })
                }
                // Focusing the input (e.g. via keyboard Tab, not just a mouse click that already
                // bubbles to the row's onClick) should also select this item.
                onFocus={() => onSelect([{ trackId, itemId: item.id }], false)}
                onSelect={() => captureSelection(item)}
                onKeyUp={() => captureSelection(item)}
                onMouseUp={() => captureSelection(item)}
              />
            </div>

            {isOn && (() => {
              const hasSelection = !!selRange && selRange.itemId === item.id && selRange.end > selRange.start;
              return (
                <div className={styles.highlight}>
                  <div className={styles.sectionTitle}>重點字</div>
                  <div className={styles.previewBox}>{renderSpans(item.text, item.spans)}</div>
                  <div className={styles.swatches}>
                    {HIGHLIGHT_COLORS.map((c) => (
                      <button
                        key={c}
                        type="button"
                        className={styles.swatch}
                        style={{ background: c }}
                        title={c}
                        disabled={!hasSelection}
                        // Keep the input focused (and its selection intact) instead of blurring it.
                        onMouseDown={(e) => e.preventDefault()}
                        onClick={() => applyColor(trackId, item, c)}
                      />
                    ))}
                  </div>
                  {!hasSelection && <div className={styles.empty}>在上方句子裡選取要標記的字，再點顏色</div>}
                  <div className={styles.rowBtns}>
                    <button
                      type="button"
                      className={styles.applyBtn}
                      onClick={() => dispatch({ type: "clearSpans", sel: { trackId, itemId: item.id } })}
                    >
                      還原樣式
                    </button>
                  </div>
                </div>
              );
            })()}
          </div>
        );
      })}
    </div>
  );
}
