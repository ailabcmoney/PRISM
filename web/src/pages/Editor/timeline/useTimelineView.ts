import { useCallback, useState } from "react";
import type { View } from "./geometry";

const MIN_SPAN = 2; // seconds; below this, dragging gets absurdly sensitive

const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi);

export function useTimelineView(total: number) {
  const full = Math.max(MIN_SPAN, total);
  const [view, setViewState] = useState<View>({ start: 0, end: full });

  const setView = useCallback(
    (start: number, span: number) => {
      const s = clamp(span, MIN_SPAN, full);
      const st = clamp(start, 0, Math.max(0, full - s));
      setViewState({ start: st, end: st + s });
    },
    [full],
  );

  /** Zoom around anchorT: the time under the cursor stays at the same screen position. */
  const zoomAt = useCallback(
    (factor: number, anchorT: number) => {
      setViewState((v) => {
        const span = v.end - v.start;
        const ratio = clamp((anchorT - v.start) / (span || 1), 0, 1);
        const next = clamp(span * factor, MIN_SPAN, full);
        const start = clamp(anchorT - ratio * next, 0, Math.max(0, full - next));
        return { start, end: start + next };
      });
    },
    [full],
  );

  const scrollBy = useCallback(
    (deltaSec: number) => {
      setViewState((v) => {
        const span = v.end - v.start;
        const start = clamp(v.start + deltaSec, 0, Math.max(0, full - span));
        return { start, end: start + span };
      });
    },
    [full],
  );

  const fitAll = useCallback(() => setViewState({ start: 0, end: full }), [full]);

  const zoomIn = useCallback(
    () => setViewState((v) => {
      const mid = (v.start + v.end) / 2;
      const next = clamp((v.end - v.start) / 1.4, MIN_SPAN, full);
      const start = clamp(mid - next / 2, 0, Math.max(0, full - next));
      return { start, end: start + next };
    }),
    [full],
  );

  const zoomOut = useCallback(
    () => setViewState((v) => {
      const mid = (v.start + v.end) / 2;
      const next = clamp((v.end - v.start) * 1.4, MIN_SPAN, full);
      const start = clamp(mid - next / 2, 0, Math.max(0, full - next));
      return { start, end: start + next };
    }),
    [full],
  );

  return { view, setView, zoomAt, scrollBy, fitAll, zoomIn, zoomOut };
}
