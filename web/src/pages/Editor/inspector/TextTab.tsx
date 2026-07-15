import type { TextItem } from "../../../types";
import { fmtClock } from "../../../lib/format";
import type { TabProps } from "./InspectorPanel";
import { primarySelection } from "./InspectorPanel";
import styles from "./InspectorPanel.module.css";

type Row = { trackId: string; item: TextItem };

/** 逐字稿分頁: fix typos only. Every text item across all text tracks, sorted by start time;
 * each row is an editable input. Clicking a row selects that item (style tab + preview follow)
 * and moves the playhead to its start, so the preview shows the row being edited. */
export function TextTab({ clip, selection, dispatch, onSelect }: TabProps) {
  const sel = primarySelection(selection);

  const rows: Row[] = clip.tracks
    .filter((t) => t.kind === "text")
    .flatMap((t) => t.items.filter((i): i is TextItem => i.kind === "text").map((item) => ({ trackId: t.id, item })))
    .sort((a, b) => a.item.start - b.item.start);

  if (!rows.length) return <div className={styles.empty}>這支備選片還沒有文字。到「樣式」分頁可以新增。</div>;

  return (
    <div className={styles.textRows}>
      {rows.map(({ trackId, item }) => {
        const on = sel?.trackId === trackId && sel?.itemId === item.id;
        return (
          <div
            key={item.id}
            className={`${styles.textRow} ${on ? styles.on : ""}`}
            onClick={() => onSelect([{ trackId, itemId: item.id }], false, item.start)}
          >
            <span className={styles.timecode}>{fmtClock(item.start)}</span>
            <input
              className={styles.textInput}
              type="text"
              value={item.text}
              onFocus={() => onSelect([{ trackId, itemId: item.id }], false, item.start)}
              onChange={(e) => dispatch({ type: "setTextContent", sel: { trackId, itemId: item.id }, text: e.target.value })}
            />
          </div>
        );
      })}
    </div>
  );
}
