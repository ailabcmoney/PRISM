import type { Clip, FilterItem, Selection, Track, TrackItem, VideoSegment } from "../../../types";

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

export const totalDur = (clip: Clip) => clip.segments.reduce((a, s) => a + segDur(s), 0);

/** Which segment is on screen at finished-timeline second `t`. */
export const segAt = (clip: Clip, t: number) =>
  segLayout(clip).find((l) => t >= l.start && t < l.end)?.seg;

const overlaps = (i: TrackItem, t: number) => t >= i.start && t < i.end;

/** Items visible at time t. Hidden tracks are skipped — that is what the eye toggle means. */
export function itemsAt(clip: Clip, t: number): { track: Track; item: TrackItem }[] {
  return clip.tracks
    .filter((tr) => !tr.hidden)
    .flatMap((tr) => tr.items.filter((i) => overlaps(i, t)).map((item) => ({ track: tr, item })));
}

/** The filter in force at time t. Later tracks win when two filter blocks overlap. */
export function activeFilter(clip: Clip, t: number): FilterItem | undefined {
  const hits = itemsAt(clip, t)
    .map((x) => x.item)
    .filter((i): i is FilterItem => i.kind === "filter");
  return hits[hits.length - 1];
}

export const trackOf = (clip: Clip, itemId: string) =>
  clip.tracks.find((tr) => tr.items.some((i) => i.id === itemId));

export function findItem(clip: Clip, sel: Selection): TrackItem | undefined {
  return clip.tracks.find((tr) => tr.id === sel.trackId)?.items.find((i) => i.id === sel.itemId);
}
