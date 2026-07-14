import type { Clip, Selection } from "../../../types";
import { fmtClock } from "../../../lib/format";
import type { EditorAction } from "../state/editorReducer";
import styles from "./InspectorPanel.module.css";

type Props = {
  clip: Clip;
  selection: Selection[];
  onDispatch: (a: EditorAction) => void;
  onSelect: (sel: Selection[], additive: boolean) => void;
};

export function TextList({ clip, selection, onDispatch, onSelect }: Props) {
  const rows = clip.textTracks
    .flatMap((t) => t.items.map((item) => ({ item, kind: t.kind })))
    .sort((a, b) => a.item.start - b.item.start);

  if (!rows.length) return <p className={styles.hint}>這支備選片還沒有文字。</p>;

  return (
    <div>
      {rows.map(({ item, kind }) => {
        const on = selection.some((s) => s.kind === "text" && s.id === item.id);
        return (
          <div
            key={item.id}
            className={`${styles.textRow} ${on ? styles.on : ""}`}
            onClick={() => onSelect([{ kind: "text", id: item.id }], false)}
          >
            <span className={styles.time}>{fmtClock(item.start)}–{fmtClock(item.end)}</span>
            <span className={styles.kind}>{kind === "subtitle" ? "字幕" : "花字"}</span>
            <input
              className={styles.textInput}
              value={item.text}
              onChange={(ev) => onDispatch({ type: "setTextContent", itemId: item.id, text: ev.target.value })}
            />
          </div>
        );
      })}
    </div>
  );
}
