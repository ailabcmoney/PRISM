export type View = { start: number; end: number };

/** Horizontal padding inside a track, so the first/last block is not flush against the edge. */
export const TRACK_PAD = 8;

export const pxPerSec = (view: View, width: number) =>
  Math.max(1, width - 2 * TRACK_PAD) / Math.max(0.001, view.end - view.start);

export const t2x = (t: number, view: View, width: number) =>
  TRACK_PAD + (t - view.start) * pxPerSec(view, width);

export const x2t = (x: number, view: View, width: number) =>
  view.start + (x - TRACK_PAD) / pxPerSec(view, width);
