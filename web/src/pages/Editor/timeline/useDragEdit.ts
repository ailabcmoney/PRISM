import { useCallback, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import type { Clip, Selection } from "../../../types";
import type { EditorAction } from "../state/editorReducer";
import { segLayout } from "../state/derive";
import { pxPerSec, x2t, type View } from "./geometry";

const SNAP_PX = 8;

type DragState =
  | { mode: "move"; sel: Selection; startX: number; lastDelta: number }
  | { mode: "resize-start" | "resize-end"; sel: Selection; startX: number }
  | { mode: "marquee"; startX: number; startY: number; x: number; y: number };

type Args = {
  clip: Clip;
  view: View;
  width: number;
  playhead: number;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean) => void;
  dispatch: (a: EditorAction) => void;
};

const sameSel = (a: Selection, b: Selection) => a.trackId === b.trackId && a.itemId === b.itemId;

export function useDragEdit({ clip, view, width, playhead, selection, onSelect, dispatch }: Args) {
  const [drag, setDrag] = useState<DragState | null>(null);
  const dragRef = useRef<DragState | null>(null);
  dragRef.current = drag;

  // Time the drag is currently snapped to (for the Timeline's guide line), and the floating
  // "new position" readout that follows the cursor. Both are drag-session-scoped UI state, not
  // part of DragState itself since they don't affect the drag's own state machine.
  const [snapLineT, setSnapLineT] = useState<number | null>(null);
  const [dragTooltip, setDragTooltip] = useState<{ x: number; y: number; t: number } | null>(null);

  /** Times worth snapping to: playhead + every segment boundary. */
  const snapTargets = useCallback(() => {
    const layout = segLayout(clip);
    return [playhead, 0, ...layout.map((l) => l.end)];
  }, [clip, playhead]);

  const snap = useCallback(
    (t: number) => {
      const pps = pxPerSec(view, width);
      let value = t;
      let snappedTo: number | null = null;
      let bestPx = SNAP_PX;
      for (const target of snapTargets()) {
        const px = Math.abs((target - t) * pps);
        if (px < bestPx) {
          bestPx = px;
          value = target;
          snappedTo = target;
        }
      }
      return { value, snappedTo };
    },
    [snapTargets, view, width],
  );

  const onBlockPointerDown = useCallback(
    (ev: ReactPointerEvent<HTMLDivElement>, sel: Selection, mode: "move" | "resize-start" | "resize-end") => {
      ev.stopPropagation();
      ev.preventDefault();
      ev.currentTarget.setPointerCapture?.(ev.pointerId);

      const additive = ev.metaKey || ev.ctrlKey;
      const alreadySelected = selection.some((s) => sameSel(s, sel));
      if (!alreadySelected) onSelect([sel], additive);

      if (mode === "move") setDrag({ mode: "move", sel, startX: ev.clientX, lastDelta: 0 });
      else setDrag({ mode, sel, startX: ev.clientX });
    },
    [onSelect, selection],
  );

  const onLanePointerDown = useCallback(
    (ev: ReactPointerEvent<HTMLDivElement>) => {
      if (ev.button !== 0) return;
      const rect = ev.currentTarget.getBoundingClientRect();
      setDrag({
        mode: "marquee",
        startX: ev.clientX - rect.left,
        startY: ev.clientY - rect.top,
        x: ev.clientX - rect.left,
        y: ev.clientY - rect.top,
      });
      if (!ev.metaKey && !ev.ctrlKey) onSelect([], false);
    },
    [onSelect],
  );

  const onPointerMove = useCallback(
    (ev: ReactPointerEvent<HTMLDivElement>) => {
      const d = dragRef.current;
      if (!d) return;
      const pps = pxPerSec(view, width);
      // onPointerMove is only ever wired to the .lanes element, so currentTarget is stable
      // across every branch below.
      const rect = ev.currentTarget.getBoundingClientRect();
      const cursor = { x: ev.clientX - rect.left, y: ev.clientY - rect.top };

      if (d.mode === "move") {
        // Continuous delta dispatch: send only the incremental step since the last move,
        // not the total displacement from drag start (the reducer applies deltas, it does
        // not receive an absolute target).
        const rawDelta = (ev.clientX - d.startX) / pps;
        const step = rawDelta - d.lastDelta;
        if (Math.abs(step) < 0.0005) return;
        dispatch({ type: "moveItems", selection, deltaSec: step });
        setDrag({ ...d, lastDelta: rawDelta });

        // Move never snaps today (it dispatches a continuous delta, not an absolute target),
        // so there is no snap point to show a guide for.
        setSnapLineT(null);
        // Video segments are filtered out of moveItems by the reducer (dragging the segment
        // body only selects it, see VideoTrack.tsx), so they never actually move; showing a
        // "new start" readout for them would be misleading.
        if (d.sel.trackId === "video") {
          setDragTooltip(null);
        } else {
          const item = clip.tracks.find((tr) => tr.id === d.sel.trackId)?.items.find((i) => i.id === d.sel.itemId);
          setDragTooltip(item ? { ...cursor, t: item.start } : null);
        }
        return;
      }

      if (d.mode === "resize-start" || d.mode === "resize-end") {
        if (d.sel.trackId === "video") {
          // Segments resize in source time; convert screen delta directly, no snapping.
          const deltaSec = (ev.clientX - d.startX) / pps;
          dispatch({
            type: "resizeSegment",
            segId: d.sel.itemId,
            edge: d.mode === "resize-start" ? "start" : "end",
            deltaSec,
          });
          setDrag({ ...d, startX: ev.clientX });
          setSnapLineT(null);
          // Reads the value from before this step's dispatch lands (state updates apply on
          // the next render) — one pointermove tick of lag, imperceptible at pointer sampling
          // rates.
          const seg = clip.segments.find((s) => s.id === d.sel.itemId);
          const segT = seg ? (d.mode === "resize-start" ? seg.srcStart : seg.srcEnd) : null;
          setDragTooltip(segT != null ? { ...cursor, t: segT } : null);
        } else {
          const { value: t, snappedTo } = snap(x2t(cursor.x, view, width));
          dispatch({
            type: "resizeItem",
            sel: d.sel,
            edge: d.mode === "resize-start" ? "start" : "end",
            timeSec: t,
          });
          setSnapLineT(snappedTo);
          setDragTooltip({ ...cursor, t });
        }
        return;
      }

      if (d.mode === "marquee") {
        setDrag({ ...d, x: cursor.x, y: cursor.y });
        setSnapLineT(null);
        setDragTooltip(null);
      }
    },
    [clip, dispatch, selection, snap, view, width],
  );

  const onPointerUp = useCallback(
    (ev: ReactPointerEvent<HTMLDivElement>) => {
      const d = dragRef.current;
      setDrag(null);
      setSnapLineT(null);
      setDragTooltip(null);
      if (!d) return;

      if (d.mode === "move") {
        // Cross-track drop detection must live here (the .lanes-level pointerup), not on
        // each lane's own onPointerUp: onBlockPointerDown calls setPointerCapture, and per
        // the Pointer Events spec every subsequent pointerup is redirected to the captured
        // element, so a handler on some *other* track's lane never fires. Reading the
        // element under the release point via the DOM sidesteps capture entirely, since it
        // does hit-testing rather than relying on the event being dispatched to that element.
        if (d.sel.trackId === "video") return; // video items never move to another track
        const el = document.elementFromPoint(ev.clientX, ev.clientY);
        const laneEl = el?.closest<HTMLElement>("[data-track-id]");
        const targetTrackId = laneEl?.dataset.trackId;
        if (!targetTrackId || targetTrackId === "video" || targetTrackId === d.sel.trackId) return;
        // Only same-kind tracks accept cross-track drops; the reducer also guards this, but
        // the UI should not let a block visually land on a track of a different kind.
        const sourceTrack = clip.tracks.find((tr) => tr.id === d.sel.trackId);
        const destTrack = clip.tracks.find((tr) => tr.id === targetTrackId);
        if (!sourceTrack || !destTrack || sourceTrack.kind !== destTrack.kind) return;
        dispatch({ type: "moveItemToTrack", sel: d.sel, toTrackId: targetTrackId });
        return;
      }

      if (d.mode !== "marquee") return;

      // Marquee: select every block whose time range intersects the swept x-range.
      const x1 = Math.min(d.startX, d.x);
      const x2 = Math.max(d.startX, d.x);
      if (x2 - x1 < 4) return;
      const tA = x2t(x1, view, width);
      const tB = x2t(x2, view, width);
      const hit = (i: { start: number; end: number }) => i.start < tB && i.end > tA;

      const picked: Selection[] = [
        ...segLayout(clip)
          .filter(hit)
          .map((l): Selection => ({ trackId: "video", itemId: l.seg.id })),
        ...clip.tracks
          .filter((tr) => !tr.locked)
          .flatMap((tr) => tr.items.filter(hit).map((i): Selection => ({ trackId: tr.id, itemId: i.id }))),
      ];
      onSelect(picked, ev.metaKey || ev.ctrlKey);
    },
    [clip, dispatch, onSelect, view, width],
  );

  const marquee =
    drag?.mode === "marquee"
      ? {
          x: Math.min(drag.startX, drag.x),
          y: Math.min(drag.startY, drag.y),
          w: Math.abs(drag.x - drag.startX),
          h: Math.abs(drag.y - drag.startY),
        }
      : null;

  return {
    onBlockPointerDown,
    onLanePointerDown,
    onPointerMove,
    onPointerUp,
    marquee,
    dragging: !!drag,
    snapLineT,
    dragTooltip,
  };
}
