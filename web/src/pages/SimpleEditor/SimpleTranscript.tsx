import type { Clip, Selection, TextItem } from "../../types";
import { fmtClock } from "../../lib/format";
import type { EditorAction } from "../Editor/state/editorReducer";
import styles from "./SimpleEditorPage.module.css";

type Props = {
  clip: Clip;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean, jumpToSec?: number) => void;
  dispatch: (a: EditorAction) => void;
};

/** Always-on transcript list: fix typos + click a row to select its text block. */
export function SimpleTranscript({ clip, selection, onSelect, dispatch }: Props) {
  const sel = selection.length === 1 ? selection[0] : undefined;
  const rows = clip.tracks
    .filter((t) => t.kind === "text")
    .flatMap((t) => t.items.filter((i): i is TextItem => i.kind === "text").map((item) => ({ trackId: t.id, item })))
    .sort((a, b) => a.item.start - b.item.start);

  if (!rows.length) return <div className={styles.empty}>這支備選片沒有文字。</div>;

  return (
    <div className={styles.rows}>
      {rows.map(({ trackId, item }) => {
        const on = sel?.trackId === trackId && sel?.itemId === item.id;
        return (
          <div
            key={item.id}
            className={`${styles.row} ${on ? styles.rowOn : ""}`}
            onClick={() => onSelect([{ trackId, itemId: item.id }], false, item.start)}
          >
            <span className={styles.rowTime}>{fmtClock(item.start)}</span>
            <input
              className={styles.rowInput}
              value={item.text}
              onFocus={() => onSelect([{ trackId, itemId: item.id }], false, item.start)}
              onChange={(ev) => dispatch({ type: "setTextContent", sel: { trackId, itemId: item.id }, text: ev.target.value })}
            />
          </div>
        );
      })}
    </div>
  );
}
