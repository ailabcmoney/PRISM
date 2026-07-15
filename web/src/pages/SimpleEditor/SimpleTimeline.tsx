import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import type { Clip, Selection, TrackItem, TrackKind } from "../../types";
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
  // Segment trim is delta-based (resizeSegment takes deltaSec), so track the applied delta like "move".
  | { mode: "seg-start" | "seg-end"; segId: string; startX: number; applied: number }
  | { mode: "scrub" };

const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi);

// Category label + monochrome icon per lane, mirroring the professional editor's TrackHead.
const KIND_LABEL: Record<TrackKind, string> = { text: "文字", sticker: "貼圖", vfx: "特效", filter: "濾鏡" };
const KIND_ICON: Record<TrackKind, ReactNode> = {
  text: (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <rect x="3" y="5" width="18" height="14" rx="2.5" />
      <path d="M7 10.5h5" />
      <path d="M7 14h10" />
    </svg>
  ),
  sticker: (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M8 3.5h8A4.5 4.5 0 0 1 20.5 8v4L12.5 20.5H8A4.5 4.5 0 0 1 3.5 16V8A4.5 4.5 0 0 1 8 3.5z" />
      <path d="M12.5 20.5V16a4 4 0 0 1 4-4h4" />
    </svg>
  ),
  vfx: (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" />
    </svg>
  ),
  filter: (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden>
      <path d="M4 6h16" />
      <circle cx="9" cy="6" r="2" fill="currentColor" stroke="none" />
      <path d="M4 12h16" />
      <circle cx="15" cy="12" r="2" fill="currentColor" stroke="none" />
      <path d="M4 18h16" />
      <circle cx="10" cy="18" r="2" fill="currentColor" stroke="none" />
    </svg>
  ),
};
const VIDEO_ICON: ReactNode = (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
    <path d="M3 9.5 20 6l1 4-17 3.5z" />
    <path d="M3 9.5 21 10v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z" />
  </svg>
);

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

      if (d.mode === "seg-start" || d.mode === "seg-end") {
        const pps = pxPerSec(view, width);
        const targetDelta = (ev.clientX - d.startX) / pps;
        const step = targetDelta - d.applied;
        dispatch({ type: "resizeSegment", segId: d.segId, edge: d.mode === "seg-start" ? "start" : "end", deltaSec: step });
        dragRef.current = { ...d, applied: targetDelta };
        return;
      }

      if (d.mode === "resize-start" || d.mode === "resize-end") {
        const t = clamp(x2t(ev.clientX - rect.left, view, width), 0, total);
        dispatch({ type: "resizeItem", sel: d.sel, edge: d.mode === "resize-start" ? "start" : "end", timeSec: t });
      }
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

  const startSegResize = (ev: React.PointerEvent, segId: string, edge: "seg-start" | "seg-end") => {
    ev.stopPropagation();
    dragRef.current = { mode: edge, segId, startX: ev.clientX, applied: 0 };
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
      <div className={styles.grid}>
        {/* left gutter: one category label per lane, aligned row-for-row with the lanes */}
        <div className={styles.heads}>
          <div className={styles.head}>
            <span className={styles.headIcon}>{VIDEO_ICON}</span>片段
          </div>
          {clip.tracks.map((tr) => (
            <div key={tr.id} className={styles.head}>
              <span className={styles.headIcon}>{KIND_ICON[tr.kind]}</span>
              {KIND_LABEL[tr.kind]}
            </div>
          ))}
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
              style={{ left: t2x(start, view, width), width: Math.max(6, t2x(end, view, width) - t2x(start, view, width) - 2) }}
              onPointerDown={(ev) => ev.stopPropagation()}
            >
              <span
                className={`${styles.handle} ${styles.handleStart}`}
                onPointerDown={(ev) => startSegResize(ev, seg.id, "seg-start")}
              />
              <span className={styles.blockLabel}>{fmtClock(end - start)}</span>
              <span
                className={`${styles.handle} ${styles.handleEnd}`}
                onPointerDown={(ev) => startSegResize(ev, seg.id, "seg-end")}
              />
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
    </div>
  );
}

function labelOf(it: TrackItem): string {
  if (it.kind === "text") return it.text;
  if (it.kind === "sticker") return it.assetId;
  if (it.kind === "vfx") return it.effectId;
  return it.filterId;
}
