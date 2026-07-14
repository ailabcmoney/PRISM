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
  onBlockPointerDown: (ev: React.PointerEvent, sel: Selection, mode: "move" | "resize-start" | "resize-end") => void;
  onSwap: (segId: string, toIndex: number) => void;
};

export function VideoTrack({ clip, view, width, selection, onBlockPointerDown, onSwap }: Props) {
  const laid = segLayout(clip);
  const isOn = (id: string) => selection.some((s) => s.kind === "segment" && s.id === id);

  return (
    <div className={styles.track}>
      {laid.map(({ seg, start, end }, idx) => {
        const left = t2x(start, view, width);
        const right = t2x(end, view, width);
        const filter = findFilter(seg.filter);
        const sel: Selection = { kind: "segment", id: seg.id };
        return (
          <div
            key={seg.id}
            className={`${styles.block} ${styles.segBlock} ${isOn(seg.id) ? styles.on : ""}`}
            style={{ left, width: Math.max(2, right - left - 2) }}
            // Segments are contiguous, so dragging the body cannot reposition them (the
            // reducer's moveItems filters segments out); this handler only exists to select.
            onPointerDown={(ev) => onBlockPointerDown(ev, sel, "move")}
          >
            <div
              className={`${styles.handle} ${styles.handleStart}`}
              onPointerDown={(ev) => onBlockPointerDown(ev, sel, "resize-start")}
            />
            <div className={styles.blockTitle}>{filter?.name ?? "無濾鏡"}</div>
            <div className={styles.blockSub}>{(end - start).toFixed(1)}s</div>
            {idx < laid.length - 1 && (
              <button
                type="button"
                className={styles.swapBtn}
                onClick={(ev) => {
                  ev.stopPropagation();
                  onSwap(seg.id, idx + 1);
                }}
                title="與下一段交換順序"
              >
                ⇄
              </button>
            )}
            <div
              className={`${styles.handle} ${styles.handleEnd}`}
              onPointerDown={(ev) => onBlockPointerDown(ev, sel, "resize-end")}
            />
          </div>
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
