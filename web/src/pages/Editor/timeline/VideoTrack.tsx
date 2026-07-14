import type { Clip, Selection } from "../../../types";
import { segLayout } from "../state/derive";
import { t2x, type View } from "./geometry";
import { findFilter } from "../../../mock";
import styles from "./Track.module.css";

type Props = {
  clip: Clip;
  view: View;
  width: number;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean) => void;
};

export function VideoTrack({ clip, view, width, selection, onSelect }: Props) {
  const laid = segLayout(clip);
  const isOn = (id: string) => selection.some((s) => s.kind === "segment" && s.id === id);

  return (
    <div className={styles.track}>
      {laid.map(({ seg, start, end }) => {
        const left = t2x(start, view, width);
        const right = t2x(end, view, width);
        const filter = findFilter(seg.filter);
        return (
          <button
            key={seg.id}
            type="button"
            className={`${styles.block} ${styles.segBlock} ${isOn(seg.id) ? styles.on : ""}`}
            style={{ left, width: Math.max(2, right - left - 2) }}
            onClick={(ev) => onSelect([{ kind: "segment", id: seg.id }], ev.metaKey || ev.ctrlKey)}
          >
            <div className={styles.blockTitle}>{filter?.name ?? "無濾鏡"}</div>
            <div className={styles.blockSub}>{(end - start).toFixed(1)}s</div>
          </button>
        );
      })}
      {laid.slice(0, -1).map(({ seg, end }) => (
        <div
          key={`tr-${seg.id}`}
          className={styles.transition}
          style={{ left: t2x(end, view, width) }}
          title={`轉場：${seg.transitionOut ?? "硬切"}`}
        />
      ))}
    </div>
  );
}
