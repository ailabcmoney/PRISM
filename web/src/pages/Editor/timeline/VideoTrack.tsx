import type { PointerEvent as ReactPointerEvent } from "react";
import type { Clip, Selection } from "../../../types";
import { segLayout } from "../state/derive";
import { fmtClock } from "../../../lib/format";
import { t2x, type View } from "./geometry";
import styles from "./Track.module.css";

type Props = {
  clip: Clip;
  view: View;
  width: number;
  selection: Selection[];
  onBlockPointerDown: (
    ev: ReactPointerEvent<HTMLDivElement>,
    sel: Selection,
    mode: "move" | "resize-start" | "resize-end",
  ) => void;
  onSwap: (segId: string, toIndex: number) => void;
  onSelectSegment: (segId: string, atSec: number) => void;
};

export function VideoTrack({ clip, view, width, selection, onBlockPointerDown, onSwap, onSelectSegment }: Props) {
  const laid = segLayout(clip);
  const isOn = (id: string) => selection.some((s) => s.trackId === "video" && s.itemId === id);
  // A transition is its own selectable entity (trackId "transition"), so clicking its marker
  // lights the marker up rather than the adjacent segment block.
  const isTransitionOn = (id: string) => selection.some((s) => s.trackId === "transition" && s.itemId === id);

  return (
    <div className={styles.track}>
      {laid.map(({ seg, start, end }, idx) => {
        const left = t2x(start, view, width);
        const right = t2x(end, view, width);
        const sel: Selection = { trackId: "video", itemId: seg.id };
        return (
          <div
            key={seg.id}
            className={`${styles.block} ${styles.segBlock} ${isOn(seg.id) ? styles.on : ""}`}
            style={{ left, width: Math.max(2, right - left - 2) }}
            // Segments are contiguous, so dragging the body cannot reposition them (the
            // reducer's moveItems filters video-track selections out); this handler only
            // exists to select the segment.
            onPointerDown={(ev) => onBlockPointerDown(ev, sel, "move")}
            title={`${seg.trigUser}：${seg.trigText}`}
          >
            <div
              className={`${styles.handle} ${styles.handleStart}`}
              onPointerDown={(ev) => onBlockPointerDown(ev, sel, "resize-start")}
            />
            <div className={styles.blockTitle}>{seg.trigText || seg.signalLabel}</div>
            <div className={styles.blockSub}>{fmtClock(end - start)}</div>
            {idx < laid.length - 1 && (
              <button
                type="button"
                className={styles.swapBtn}
                // Stop the pointerdown from bubbling to the block, whose handler would capture the
                // pointer and swallow this button's click (that's why swapping "did nothing").
                onPointerDown={(ev) => ev.stopPropagation()}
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
        <button
          key={`tr-${seg.id}`}
          type="button"
          className={`${styles.transition} ${isTransitionOn(seg.id) ? styles.on : ""}`}
          style={{ left: t2x(end, view, width) }}
          title={`轉場：${seg.transitionOut ?? "硬切"}（點擊到特效分頁更換）`}
          onPointerDown={(ev) => ev.stopPropagation()}
          onClick={() => onSelectSegment(seg.id, end)}
        >
          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d="M9 6l-5 6 5 6M15 6l5 6-5 6" />
          </svg>
          <span className={styles.transitionLabel}>{seg.transitionOut ?? "硬切"}</span>
        </button>
      ))}
    </div>
  );
}
