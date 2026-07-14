import type { Selection, TextTrack as TextTrackModel } from "../../../types";
import { t2x, type View } from "./geometry";
import styles from "./Track.module.css";

type Props = {
  track: TextTrackModel;
  view: View;
  width: number;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean) => void;
};

export function TextTrack({ track, view, width, selection, onSelect }: Props) {
  const isOn = (id: string) => selection.some((s) => s.kind === "text" && s.id === id);

  return (
    <div className={styles.track}>
      {track.items.map((item) => {
        const left = t2x(item.start, view, width);
        const right = t2x(item.end, view, width);
        return (
          <button
            key={item.id}
            type="button"
            className={`${styles.block} ${isOn(item.id) ? styles.on : ""}`}
            style={{ left, width: Math.max(2, right - left - 2) }}
            onClick={(ev) => onSelect([{ kind: "text", id: item.id }], ev.metaKey || ev.ctrlKey)}
            title={item.text}
          >
            <div className={styles.blockTitle}>{item.text}</div>
          </button>
        );
      })}
    </div>
  );
}
