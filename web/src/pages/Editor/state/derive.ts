import type { Clip, VideoSegment } from "../../../types";

export const segDur = (s: VideoSegment) => s.srcEnd - s.srcStart;

/** Segments laid end-to-end on the finished timeline. */
export function segLayout(clip: Clip): { seg: VideoSegment; start: number; end: number }[] {
  let acc = 0;
  return clip.segments.map((seg) => {
    const start = acc;
    acc += segDur(seg);
    return { seg, start, end: acc };
  });
}

export function totalDur(clip: Clip): number {
  return clip.segments.reduce((a, s) => a + segDur(s), 0);
}

/** Which segment is on screen at finished-timeline second `t`. */
export function segAt(clip: Clip, t: number): VideoSegment | undefined {
  return segLayout(clip).find((l) => t >= l.start && t < l.end)?.seg;
}
