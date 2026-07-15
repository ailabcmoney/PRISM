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

/**
 * 成品時間軸秒數 `t` → 來源原片秒數。找覆蓋 `t` 的段落，回 srcStart + 段內偏移。
 * `t` 先 clamp 到 [0, 成品總長]；落在段落邊界外（例如正好等於總長）時歸到最後一段。
 * 空段落回 undefined（呼叫端不 seek）。用於編輯台 <video> 預覽的 seek-follow。
 */
export function sourceTimeAt(clip: Clip, t: number): number | undefined {
  const layout = segLayout(clip);
  if (layout.length === 0) return undefined;
  const clamped = Math.max(0, Math.min(t, totalDur(clip)));
  const hit = layout.find((l) => clamped >= l.start && clamped < l.end) ?? layout[layout.length - 1];
  return hit.seg.srcStart + (clamped - hit.start);
}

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

/** The gap a given item may occupy on its track without overlapping neighbours.
 * lo = end of the nearest earlier block (or 0); hi = start of the nearest later block (or Infinity). */
export function neighborBounds(track: Track, itemId: string): { lo: number; hi: number } {
  const others = track.items.filter((i) => i.id !== itemId).sort((a, b) => a.start - b.start);
  const self = track.items.find((i) => i.id === itemId);
  if (!self) return { lo: 0, hi: Infinity };
  let lo = 0;
  let hi = Infinity;
  for (const o of others) {
    if (o.end <= self.start) lo = Math.max(lo, o.end);
    if (o.start >= self.end) { hi = o.start; break; }
  }
  return { lo, hi };
}
