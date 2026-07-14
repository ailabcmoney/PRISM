import { useCallback, useState } from "react";

const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi);

const LEFT_RANGE = { min: 200, max: 420 };
const LEFT_DEFAULT = 280;
const RIGHT_RANGE = { min: 280, max: 520 };
const RIGHT_DEFAULT = 344;
const TIMELINE_RANGE = { min: 180, max: 520 };
const TIMELINE_DEFAULT = 280;

/**
 * Sizes for the three resizable editor panes (left rail, right rail, timeline
 * height). Sizes live only in this component state — no persistence.
 *
 * <Splitter> owns the pointer-event mechanics (pointerdown/move/up, cursor
 * swap) and reports incremental pixel deltas via `onDrag`; this hook just
 * folds each delta into the clamped size. The sign is baked in per pane
 * because each splitter grows its neighbour in the opposite screen direction
 * (e.g. dragging the right splitter left makes the right pane wider).
 */
export function useResizableLayout() {
  const [leftW, setLeftW] = useState(LEFT_DEFAULT);
  const [rightW, setRightW] = useState(RIGHT_DEFAULT);
  const [timelineH, setTimelineH] = useState(TIMELINE_DEFAULT);

  const onDragLeft = useCallback((deltaPx: number) => {
    setLeftW((w) => clamp(w + deltaPx, LEFT_RANGE.min, LEFT_RANGE.max));
  }, []);

  const onDragRight = useCallback((deltaPx: number) => {
    setRightW((w) => clamp(w - deltaPx, RIGHT_RANGE.min, RIGHT_RANGE.max));
  }, []);

  const onDragTimeline = useCallback((deltaPx: number) => {
    setTimelineH((h) => clamp(h - deltaPx, TIMELINE_RANGE.min, TIMELINE_RANGE.max));
  }, []);

  return { leftW, rightW, timelineH, onDragLeft, onDragRight, onDragTimeline };
}
