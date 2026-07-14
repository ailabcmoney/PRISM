import type { Selection, TextTrack as TextTrackModel } from "../../../types";
import { t2x, type View } from "./geometry";
import styles from "./Track.module.css";

type Props = {
  track: TextTrackModel;
  view: View;
  width: number;
  selection: Selection[];
  onBlockPointerDown: (ev: React.PointerEvent, sel: Selection, mode: "move" | "resize-start" | "resize-end") => void;
};

export function TextTrack({ track, view, width, selection, onBlockPointerDown }: Props) {
  const isOn = (id: string) => selection.some((s) => s.kind === "text" && s.id === id);

  return (
    <div className={styles.track}>
      {track.items.map((item) => {
        const left = t2x(item.start, view, width);
        const right = t2x(item.end, view, width);
        return (
          <div
            key={item.id}
            className={`${styles.block} ${isOn(item.id) ? styles.on : ""}`}
            style={{ left, width: Math.max(2, right - left - 2) }}
            onPointerDown={(ev) => onBlockPointerDown(ev, { kind: "text", id: item.id }, "move")}
            title={item.text}
          >
            <div
              className={`${styles.handle} ${styles.handleStart}`}
              onPointerDown={(ev) => onBlockPointerDown(ev, { kind: "text", id: item.id }, "resize-start")}
            />
            <div className={styles.blockTitle}>{item.text}</div>
            <div
              className={`${styles.handle} ${styles.handleEnd}`}
              onPointerDown={(ev) => onBlockPointerDown(ev, { kind: "text", id: item.id }, "resize-end")}
            />
          </div>
        );
      })}
    </div>
  );
}
