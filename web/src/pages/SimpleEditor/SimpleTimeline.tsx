import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { Clip, Selection, TrackItem } from "../../types";
import { segLayout } from "../Editor/state/derive";
import { pxPerSec, t2x, x2t, type View } from "../Editor/timeline/geometry";
import { fmtClock } from "../../lib/format";
import type { EditorAction } from "../Editor/state/editorReducer";
import styles from "./SimpleTimeline.module.css";

type Props = {
  clip: Clip;
  total: number;
  playhead: number;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean, jumpToSec?: number) => void;
  onSetPlayhead: (t: number) => void;
  dispatch: (a: EditorAction) => void;
};

// "move" tracks the drag in delta space, same contract as the professional editor's
// useDragEdit: origStart is the item's start at pointer-down, appliedStart is the last
// target already sent to the reducer, so each pointermove only dispatches the incremental
// step (moveItems is delta-based) while the pointer keeps the same offset to the block it
// grabbed instead of snapping the block's center to the cursor.
type Drag =
  | { mode: "move"; sel: Selection; startX: number; origStart: number; appliedStart: number }
  | { mode: "resize-start" | "resize-end"; sel: Selection }
  | { mode: "scrub" };

const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi);

export function SimpleTimeline({ clip, total, playhead, selection, onSelect, onSetPlayhead, dispatch }: Props) {
  const lanesRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(600);
  const dragRef = useRef<Drag | null>(null);
  const view: View = { start: 0, end: Math.max(total, 0.001) };

  useLayoutEffect(() => {
    const el = lanesRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setWidth(el.clientWidth));
    ro.observe(el);
    setWidth(el.clientWidth);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    function move(ev: PointerEvent) {
      const d = dragRef.current;
      if (!d) return;
      const rect = lanesRef.current?.getBoundingClientRect();
      if (!rect) return;

      if (d.mode === "scrub") {
        onSetPlayhead(clamp(x2t(ev.clientX - rect.left, view, width), 0, total));
        return;
      }

      if (d.mode === "move") {
        const pps = pxPerSec(view, width);
        const targetStart = d.origStart + (ev.clientX - d.startX) / pps;
        const step = targetStart - d.appliedStart;
        dispatch({ type: "moveItems", selection: [d.sel], deltaSec: step });
        dragRef.current = { ...d, appliedStart: targetStart };
        return;
      }

      const t = clamp(x2t(ev.clientX - rect.left, view, width), 0, total);
      dispatch({ type: "resizeItem", sel: d.sel, edge: d.mode === "resize-start" ? "start" : "end", timeSec: t });
    }
    function up() {
      dragRef.current = null;
    }
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", up);
    return () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
    };
  }, [dispatch, onSetPlayhead, total, view.start, view.end, width]);

  const laid = segLayout(clip);
  const phX = t2x(playhead, view, width);
  const sel = selection.length === 1 ? selection[0] : undefined;

  const startMove = (ev: React.PointerEvent, s: Selection, it: TrackItem) => {
    ev.stopPropagation();
    onSelect([s], false, it.start);
    dragRef.current = { mode: "move", sel: s, startX: ev.clientX, origStart: it.start, appliedStart: it.start };
  };

  const startResize = (ev: React.PointerEvent, s: Selection, edge: "resize-start" | "resize-end", jumpTo: number) => {
    ev.stopPropagation();
    onSelect([s], false, jumpTo);
    dragRef.current = { mode: edge, sel: s };
  };

  return (
    <div className={styles.wrap}>
      <div className={styles.toolbar}>
        <span>成品 {fmtClock(total)}</span>
        <button
          type="button"
          className={styles.del}
          disabled={!sel}
          onClick={() => sel && dispatch({ type: "deleteSelection", selection: [sel] })}
        >
          🗑 刪除選中
        </button>
      </div>
      <div
        className={styles.lanes}
        ref={lanesRef}
        onPointerDown={(ev) => {
          dragRef.current = { mode: "scrub" };
          const r = ev.currentTarget.getBoundingClientRect();
          onSetPlayhead(clamp(x2t(ev.clientX - r.left, view, width), 0, total));
        }}
      >
        {/* video segments (read-only band) */}
        <div className={styles.lane}>
          {laid.map(({ seg, start, end }) => (
            <div
              key={seg.id}
              className={`${styles.block} ${styles.seg}`}
              style={{ left: t2x(start, view, width), width: Math.max(2, t2x(end, view, width) - t2x(start, view, width) - 2) }}
            >
              {fmtClock(end - start)}
            </div>
          ))}
        </div>
        {/* editable tracks */}
        {clip.tracks.map((tr) => (
          <div key={tr.id} className={styles.lane}>
            {tr.items.map((it) => {
              const s: Selection = { trackId: tr.id, itemId: it.id };
              const on = sel?.trackId === tr.id && sel?.itemId === it.id;
              const left = t2x(it.start, view, width);
              const w = Math.max(6, t2x(it.end, view, width) - left - 2);
              return (
                <div
                  key={it.id}
                  className={`${styles.block} ${on ? styles.on : ""}`}
                  style={{ left, width: w }}
                  onPointerDown={(ev) => startMove(ev, s, it)}
                >
                  <span
                    className={`${styles.handle} ${styles.handleStart}`}
                    onPointerDown={(ev) => startResize(ev, s, "resize-start", it.start)}
                  />
                  <span className={styles.blockLabel}>{labelOf(it)}</span>
                  <span
                    className={`${styles.handle} ${styles.handleEnd}`}
                    onPointerDown={(ev) => startResize(ev, s, "resize-end", it.start)}
                  />
                </div>
              );
            })}
          </div>
        ))}
        <div className={styles.playhead} style={{ left: phX }} />
      </div>
    </div>
  );
}

function labelOf(it: TrackItem): string {
  if (it.kind === "text") return it.text;
  if (it.kind === "sticker") return it.assetId;
  if (it.kind === "vfx") return it.effectId;
  return it.filterId;
}
