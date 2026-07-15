import type {
  Clip,
  FilterItem,
  Selection,
  StickerItem,
  TextItem,
  TextSpan,
  TextStyle,
  Track,
  TrackItem,
  TrackKind,
  VfxItem,
} from "../../../types";
import { neighborBounds, totalDur } from "./derive";

export const MIN_DUR = 0.2;

export type EditorAction =
  // items (generic across all four kinds)
  | { type: "moveItems"; selection: Selection[]; deltaSec: number }
  | { type: "resizeItem"; sel: Selection; edge: "start" | "end"; timeSec: number }
  | { type: "deleteSelection"; selection: Selection[] }
  | { type: "moveItemToTrack"; sel: Selection; toTrackId: string }
  | {
      type: "addItem";
      trackId: string;
      assetId: string;
      start: number;
      text?: string;
      x?: number;
      y?: number;
      style?: Partial<TextStyle>;
    }
  // text
  | { type: "setTextContent"; sel: Selection; text: string }
  | { type: "setTextStyle"; sel: Selection; patch: Partial<TextStyle> }
  | { type: "setTextPosition"; sel: Selection; x: number; y: number }
  | { type: "addSpan"; sel: Selection; span: TextSpan }
  | { type: "clearSpans"; sel: Selection }
  // Copies the whole selected text item's style + position (x/y) onto every text item on the
  // track — every 樣式 sub-tab's "套用到整軌" button dispatches this, regardless of which
  // sub-tab's fields the user was just looking at.
  | { type: "applyStyleToTrack"; trackId: string; style: TextStyle; x: number; y: number }
  // sticker / vfx / filter
  | { type: "setStickerPosition"; sel: Selection; x: number; y: number }
  | { type: "setStickerScale"; sel: Selection; scale: number }
  | { type: "setStickerAsset"; sel: Selection; assetId: string }
  | { type: "setVfxIntensity"; sel: Selection; intensity: number }
  | { type: "setVfxAsset"; sel: Selection; effectId: string }
  | { type: "setFilterAsset"; sel: Selection; filterId: string }
  // video segments
  | { type: "resizeSegment"; segId: string; edge: "start" | "end"; deltaSec: number }
  | { type: "reorderSegment"; segId: string; toIndex: number }
  | { type: "setTransition"; segId: string; transition: string }
  | { type: "setCover"; at: number | null }
  // tracks
  | { type: "addTrack"; kind: TrackKind; afterTrackId?: string }
  | { type: "removeTrack"; trackId: string }
  | { type: "toggleTrackHidden"; trackId: string }
  | { type: "toggleTrackLocked"; trackId: string }
  | { type: "reorderTrack"; trackId: string; toIndex: number }
  // whole-clip replacement（AI 重新編輯的回傳結果，一步進 undo 歷史）
  | { type: "replaceClip"; clip: Clip };

export const DEFAULT_TEXT_STYLE: TextStyle = {
  templateId: null,
  fontFamily: "jf-openhuninn",
  fontSize: 64,
  color: "#ffffff",
  strokeWidth: 0,
  strokeColor: "#000000",
  shadow: true,
  align: "center",
  scale: 100,
  bold: false,
  italic: false,
  strikethrough: false,
  background: null,
};

/** The four subtitle presets shown as sample "A" swatches in the 快速 style tab. Each is a
 * bundle of style-field overrides applied on click. */
export const SUBTITLE_PRESETS: { id: string; label: string; patch: Partial<TextStyle> }[] = [
  { id: "black-bg", label: "黑底白字", patch: { background: "#000000", color: "#ffffff", strokeWidth: 0 } },
  { id: "white-bg", label: "白底黑字", patch: { background: "#ffffff", color: "#000000", strokeWidth: 0 } },
  { id: "black-stroke", label: "黑邊白字", patch: { strokeColor: "#000000", strokeWidth: 3, color: "#ffffff", background: null } },
  { id: "white-stroke", label: "白邊黑字", patch: { strokeColor: "#ffffff", strokeWidth: 3, color: "#000000", background: null } },
];

const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi);

// Drag gestures produce long float positions (e.g. 75.99361763852626); round to one
// decimal place so both the stored data and the inspector readout stay tidy.
const roundPos = (v: number) => Math.round(v * 10) / 10;

/** All ids currently used anywhere in the clip — segments, tracks, items — for fresh-id generation. */
function allIds(clip: Clip): string[] {
  return [
    ...clip.segments.map((s) => s.id),
    ...clip.tracks.map((t) => t.id),
    ...clip.tracks.flatMap((t) => t.items.map((i) => i.id)),
  ];
}

const uid = (prefix: string, taken: string[]) => {
  let n = taken.length + 1;
  while (taken.includes(`${prefix}${n}`)) n += 1;
  return `${prefix}${n}`;
};

/**
 * Find the nearest free gap at/after `from` on a track, so new items never overlap existing
 * ones. Walks the sorted items with a sweep cursor: whenever a gap of at least `minLen` opens up
 * before the next item (or after the last item, up to `total`), returns it — capped at
 * `desiredLen` long. Returns null when there's no room left for even `minLen`.
 */
function findGap(
  items: { start: number; end: number }[],
  from: number,
  total: number,
  desiredLen: number,
  minLen: number,
): { start: number; end: number } | null {
  const sorted = [...items].sort((a, b) => a.start - b.start);
  let cursor = from;
  for (const it of sorted) {
    if (it.end <= cursor) continue;
    if (it.start > cursor) {
      const gapLen = Math.min(it.start, total) - cursor;
      if (gapLen >= minLen) return { start: cursor, end: cursor + Math.min(desiredLen, gapLen) };
    }
    cursor = Math.max(cursor, it.end);
    if (cursor >= total) return null;
  }
  const gapLen = total - cursor;
  return gapLen >= minLen ? { start: cursor, end: cursor + Math.min(desiredLen, gapLen) } : null;
}

const isText = (i: TrackItem): i is TextItem => i.kind === "text";
const isSticker = (i: TrackItem): i is StickerItem => i.kind === "sticker";
const isVfx = (i: TrackItem): i is VfxItem => i.kind === "vfx";
const isFilter = (i: TrackItem): i is FilterItem => i.kind === "filter";

/** Shift one item's start/end by delta, clamped to [0, total] and to its track neighbours; length
 * is preserved. */
function shiftItem<T extends { id: string; start: number; end: number }>(
  track: Track,
  item: T,
  delta: number,
  total: number,
): T {
  const len = item.end - item.start;
  const { lo, hi } = neighborBounds(track, item.id);
  const cap = Math.min(hi, total);
  const start = Math.min(Math.max(item.start + delta, lo), Math.max(lo, cap - len));
  return { ...item, start, end: start + len };
}

/** Drag one edge of an item, clamped so it never gets shorter than MIN_DUR, leaves [0, total], or
 * overlaps its track neighbours. */
function fitEdge<T extends { id: string; start: number; end: number }>(
  track: Track,
  item: T,
  edge: "start" | "end",
  timeSec: number,
  total: number,
): T {
  const { lo, hi } = neighborBounds(track, item.id);
  if (edge === "start") {
    return { ...item, start: clamp(timeSec, lo, item.end - MIN_DUR) };
  }
  return { ...item, end: clamp(timeSec, item.start + MIN_DUR, Math.min(hi, total)) };
}

/** Update the item matched by `sel`, narrowed to kind `T`, inside its own track. Locked tracks are not special-cased here (see reducer notes). */
function mapTrackItem<T extends TrackItem>(
  clip: Clip,
  sel: Selection,
  guard: (item: TrackItem) => item is T,
  fn: (item: T) => T,
): Clip {
  return {
    ...clip,
    tracks: clip.tracks.map((tr) => {
      if (tr.id !== sel.trackId) return tr;
      return {
        ...tr,
        items: tr.items.map((item) => (item.id === sel.itemId && guard(item) ? fn(item) : item)),
      };
    }),
  };
}

export function editorReducer(clip: Clip, action: EditorAction): Clip {
  switch (action.type) {
    case "replaceClip":
      return action.clip.id === clip.id ? action.clip : clip;
    case "moveItems": {
      const total = totalDur(clip);
      const targets = new Set(
        action.selection.filter((s) => s.trackId !== "video").map((s) => `${s.trackId}:${s.itemId}`),
      );
      return {
        ...clip,
        tracks: clip.tracks.map((tr) => {
          if (tr.locked) return tr;
          return {
            ...tr,
            items: tr.items.map((item) =>
              targets.has(`${tr.id}:${item.id}`) ? shiftItem(tr, item, action.deltaSec, total) : item,
            ),
          };
        }),
      };
    }

    case "resizeItem": {
      const { trackId, itemId } = action.sel;
      if (trackId === "video") return clip;
      const total = totalDur(clip);
      return {
        ...clip,
        tracks: clip.tracks.map((tr) => {
          if (tr.id !== trackId || tr.locked) return tr;
          return {
            ...tr,
            items: tr.items.map((item) =>
              item.id === itemId ? fitEdge(tr, item, action.edge, action.timeSec, total) : item,
            ),
          };
        }),
      };
    }

    case "deleteSelection": {
      const segIds = action.selection.filter((s) => s.trackId === "video").map((s) => s.itemId);
      const itemTargets = new Set(
        action.selection.filter((s) => s.trackId !== "video").map((s) => `${s.trackId}:${s.itemId}`),
      );

      // Never delete the last remaining segment.
      const segments =
        segIds.length && clip.segments.length > segIds.length
          ? clip.segments.filter((s) => !segIds.includes(s.id))
          : clip.segments;
      const segmentsFinal = segments.map((s, i) => (i === segments.length - 1 ? { ...s, transitionOut: null } : s));

      const newTotal = segmentsFinal.reduce((a, s) => a + (s.srcEnd - s.srcStart), 0);

      // Clamp every track's items to the (possibly shorter) new total duration,
      // dropping the ones that fell entirely off the end.
      const fitToTotal = (item: TrackItem): TrackItem | null => {
        if (item.start >= newTotal) return null;
        const end = Math.min(item.end, newTotal);
        if (end - item.start < MIN_DUR) return null;
        return { ...item, end };
      };

      const tracks = clip.tracks.map((tr) => {
        const items = tr.locked ? tr.items : tr.items.filter((item) => !itemTargets.has(`${tr.id}:${item.id}`));
        return {
          ...tr,
          items: items.map(fitToTotal).filter((i): i is TrackItem => i !== null),
        };
      });

      return { ...clip, segments: segmentsFinal, tracks };
    }

    case "moveItemToTrack": {
      const { trackId, itemId } = action.sel;
      if (trackId === "video") return clip;
      const source = clip.tracks.find((tr) => tr.id === trackId);
      const dest = clip.tracks.find((tr) => tr.id === action.toTrackId);
      if (!source || !dest || source.id === dest.id) return clip;
      if (source.locked || dest.locked) return clip;
      if (source.kind !== dest.kind) return clip;
      const item = source.items.find((i) => i.id === itemId);
      if (!item) return clip;
      return {
        ...clip,
        tracks: clip.tracks.map((tr) => {
          if (tr.id === source.id) return { ...tr, items: tr.items.filter((i) => i.id !== itemId) };
          if (tr.id === dest.id) return { ...tr, items: [...tr.items, item] };
          return tr;
        }),
      };
    }

    case "addItem": {
      const target = clip.tracks.find((tr) => tr.id === action.trackId);
      if (!target || target.locked) return clip;

      const total = totalDur(clip);
      const desiredStart = clamp(action.start, 0, total);
      // Same-track items must never overlap: search forward from the requested start for the
      // nearest free gap instead of just dropping the new item wherever it was asked for.
      const gap = findGap(target.items, desiredStart, total, 2, MIN_DUR);
      if (!gap) return clip;
      const { start, end } = gap;
      const ids = allIds(clip);

      const itemId = uid(`${clip.id}-${target.kind}`, ids);
      let item: TrackItem;
      switch (target.kind) {
        case "text": {
          // Same clamping rule as setTextStyle's patch, applied here since an add can also carry
          // a caller-supplied scale override (see StyleTab's pre-add style picker).
          const stylePatch = { ...action.style };
          if (stylePatch.scale !== undefined) stylePatch.scale = clamp(stylePatch.scale, 40, 150);
          item = {
            id: itemId,
            kind: "text",
            start,
            end,
            text: action.text ?? "新文字",
            x: 50,
            y: 50,
            style: { ...DEFAULT_TEXT_STYLE, ...stylePatch },
            spans: [],
          };
          break;
        }
        case "sticker": {
          // A drop straight onto the preview stage carries its own x/y (where the pointer let
          // go); anything else (drag onto a timeline lane, etc.) falls back to dead center.
          const x = action.x !== undefined ? roundPos(clamp(action.x, 0, 100)) : 50;
          const y = action.y !== undefined ? roundPos(clamp(action.y, 0, 100)) : 50;
          item = { id: itemId, kind: "sticker", start, end, assetId: action.assetId, x, y, scale: 100 };
          break;
        }
        case "vfx":
          item = { id: itemId, kind: "vfx", start, end, effectId: action.assetId, intensity: 100 };
          break;
        case "filter":
          item = { id: itemId, kind: "filter", start, end, filterId: action.assetId };
          break;
      }

      const targetId = target.id;
      return { ...clip, tracks: clip.tracks.map((tr) => (tr.id === targetId ? { ...tr, items: [...tr.items, item] } : tr)) };
    }

    case "setTextContent":
      return mapTrackItem(clip, action.sel, isText, (i) => ({ ...i, text: action.text }));

    case "setTextStyle": {
      const patch = { ...action.patch };
      if (patch.scale !== undefined) patch.scale = clamp(patch.scale, 40, 150);
      return mapTrackItem(clip, action.sel, isText, (i) => ({ ...i, style: { ...i.style, ...patch } }));
    }

    case "setTextPosition":
      return mapTrackItem(clip, action.sel, isText, (i) => ({
        ...i,
        x: roundPos(clamp(action.x, 0, 100)),
        y: roundPos(clamp(action.y, 0, 100)),
      }));

    case "addSpan": {
      const newSpan = action.span;
      const newEnd = newSpan.start + newSpan.length;
      return mapTrackItem(clip, action.sel, isText, (i) => ({
        ...i,
        // Drop any existing span that intersects the new range, then add the new one.
        spans: [...i.spans.filter((s) => s.start + s.length <= newSpan.start || s.start >= newEnd), newSpan],
      }));
    }

    case "clearSpans":
      return mapTrackItem(clip, action.sel, isText, (i) => ({ ...i, spans: [] }));

    case "applyStyleToTrack":
      return {
        ...clip,
        tracks: clip.tracks.map((tr) =>
          tr.id !== action.trackId
            ? tr
            : {
                ...tr,
                items: tr.items.map((i) =>
                  isText(i) ? { ...i, style: { ...action.style }, x: action.x, y: action.y } : i,
                ),
              },
        ),
      };

    case "setStickerPosition":
      return mapTrackItem(clip, action.sel, isSticker, (i) => ({
        ...i,
        x: roundPos(clamp(action.x, 0, 100)),
        y: roundPos(clamp(action.y, 0, 100)),
      }));

    case "setStickerScale":
      return mapTrackItem(clip, action.sel, isSticker, (i) => ({ ...i, scale: clamp(action.scale, 40, 150) }));

    // In-place asset swap: replaces the sticker image without touching timing/position/scale.
    case "setStickerAsset":
      return mapTrackItem(clip, action.sel, isSticker, (i) => ({ ...i, assetId: action.assetId }));

    case "setVfxIntensity":
      return mapTrackItem(clip, action.sel, isVfx, (i) => ({ ...i, intensity: clamp(action.intensity, 40, 150) }));

    // In-place asset swap: replaces the effect without touching timing/intensity.
    case "setVfxAsset":
      return mapTrackItem(clip, action.sel, isVfx, (i) => ({ ...i, effectId: action.effectId }));

    case "setFilterAsset":
      return mapTrackItem(clip, action.sel, isFilter, (i) => ({ ...i, filterId: action.filterId }));

    case "resizeSegment":
      return {
        ...clip,
        segments: clip.segments.map((s) => {
          if (s.id !== action.segId) return s;
          if (action.edge === "start") {
            const srcStart = clamp(s.srcStart + action.deltaSec, 0, s.srcEnd - MIN_DUR);
            return { ...s, srcStart };
          }
          const srcEnd = Math.max(s.srcStart + MIN_DUR, s.srcEnd + action.deltaSec);
          return { ...s, srcEnd };
        }),
      };

    case "reorderSegment": {
      const from = clip.segments.findIndex((s) => s.id === action.segId);
      if (from < 0) return clip;
      const to = clamp(action.toIndex, 0, clip.segments.length - 1);
      if (to === from) return clip;
      const segments = [...clip.segments];
      const [moved] = segments.splice(from, 1);
      segments.splice(to, 0, moved);
      // The last segment never carries a transition.
      return {
        ...clip,
        segments: segments.map((s, i) =>
          i === segments.length - 1 ? { ...s, transitionOut: null } : { ...s, transitionOut: s.transitionOut ?? "硬切" },
        ),
      };
    }

    case "setTransition":
      return {
        ...clip,
        segments: clip.segments.map((s, i) =>
          s.id === action.segId && i < clip.segments.length - 1 ? { ...s, transitionOut: action.transition } : s,
        ),
      };

    case "setCover": {
      const total = totalDur(clip);
      const at = action.at === null ? null : clamp(action.at, 0, total);
      return { ...clip, coverAt: at };
    }

    case "addTrack": {
      const id = uid(`${clip.id}-tk-${action.kind}`, allIds(clip));
      const newTrack = { id, kind: action.kind, hidden: false, locked: false, items: [] };
      if (!action.afterTrackId) return { ...clip, tracks: [...clip.tracks, newTrack] };
      const at = clip.tracks.findIndex((tr) => tr.id === action.afterTrackId);
      if (at < 0) return { ...clip, tracks: [...clip.tracks, newTrack] };
      const tracks = [...clip.tracks];
      tracks.splice(at + 1, 0, newTrack);
      return { ...clip, tracks };
    }

    case "removeTrack": {
      const target = clip.tracks.find((tr) => tr.id === action.trackId);
      if (!target) return clip;
      const sameKindCount = clip.tracks.filter((tr) => tr.kind === target.kind).length;
      if (sameKindCount <= 1) return clip;
      return { ...clip, tracks: clip.tracks.filter((tr) => tr.id !== action.trackId) };
    }

    case "toggleTrackHidden":
      return { ...clip, tracks: clip.tracks.map((tr) => (tr.id === action.trackId ? { ...tr, hidden: !tr.hidden } : tr)) };

    case "toggleTrackLocked":
      return { ...clip, tracks: clip.tracks.map((tr) => (tr.id === action.trackId ? { ...tr, locked: !tr.locked } : tr)) };

    case "reorderTrack": {
      const from = clip.tracks.findIndex((t) => t.id === action.trackId);
      if (from < 0) return clip;
      const to = Math.min(Math.max(action.toIndex, 0), clip.tracks.length - 1);
      if (to === from) return clip;
      const tracks = [...clip.tracks];
      const [moved] = tracks.splice(from, 1);
      tracks.splice(to, 0, moved);
      return { ...clip, tracks };
    }
  }
}
