import type { Clip, Selection, StickerItem, TextItem, TextStyle, VfxItem } from "../../../types";
import { segDur, totalDur } from "./derive";

export const MIN_DUR = 0.2;

export type EditorAction =
  | { type: "setTextContent"; itemId: string; text: string }
  | { type: "setTextStyle"; itemId: string; patch: Partial<TextStyle> }
  | { type: "applyStyleToTrack"; trackId: string; style: TextStyle }
  | { type: "moveItems"; selection: Selection[]; deltaSec: number }
  | { type: "moveTextToTrack"; itemId: string; trackId: string }
  | { type: "resizeItem"; sel: Selection; edge: "start" | "end"; timeSec: number }
  | { type: "resizeSegment"; segId: string; edge: "start" | "end"; deltaSec: number }
  | { type: "reorderSegment"; segId: string; toIndex: number }
  | { type: "setSegmentFilter"; segId: string; filterId: string }
  | { type: "setTransition"; segId: string; transition: string }
  | { type: "addTextTrack"; kind: "subtitle" | "fancy" }
  | { type: "removeTextTrack"; trackId: string }
  | { type: "addSticker"; assetId: string; start: number }
  | { type: "addVfx"; effectId: string; start: number }
  | { type: "deleteSelection"; selection: Selection[] };

const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi);
const uid = (prefix: string, taken: string[]) => {
  let n = taken.length + 1;
  while (taken.includes(`${prefix}${n}`)) n += 1;
  return `${prefix}${n}`;
};

const allTextItems = (clip: Clip) => clip.textTracks.flatMap((t) => t.items);

function mapTextItem(clip: Clip, itemId: string, fn: (item: TextItem) => TextItem): Clip {
  return {
    ...clip,
    textTracks: clip.textTracks.map((t) => ({
      ...t,
      items: t.items.map((i) => (i.id === itemId ? fn(i) : i)),
    })),
  };
}

/** Shift one item's start/end by delta, clamped to [0, total]; length is preserved. */
function shift<T extends { start: number; end: number }>(item: T, delta: number, total: number): T {
  const len = item.end - item.start;
  const start = clamp(item.start + delta, 0, Math.max(0, total - len));
  return { ...item, start, end: start + len };
}

export function editorReducer(clip: Clip, action: EditorAction): Clip {
  const total = totalDur(clip);

  switch (action.type) {
    case "setTextContent":
      return mapTextItem(clip, action.itemId, (i) => ({ ...i, text: action.text }));

    case "setTextStyle":
      return mapTextItem(clip, action.itemId, (i) => ({ ...i, style: { ...i.style, ...action.patch } }));

    case "applyStyleToTrack":
      return {
        ...clip,
        textTracks: clip.textTracks.map((t) =>
          t.id !== action.trackId ? t : { ...t, items: t.items.map((i) => ({ ...i, style: { ...action.style } })) },
        ),
      };

    case "moveItems": {
      const ids = (kind: Selection["kind"]) =>
        action.selection.filter((s) => s.kind === kind).map((s) => s.id);
      const textIds = ids("text");
      const stickerIds = ids("sticker");
      const vfxIds = ids("vfx");
      return {
        ...clip,
        textTracks: clip.textTracks.map((t) => ({
          ...t,
          items: t.items.map((i) => (textIds.includes(i.id) ? shift(i, action.deltaSec, total) : i)),
        })),
        stickers: clip.stickers.map((s) => (stickerIds.includes(s.id) ? shift(s, action.deltaSec, total) : s)),
        vfx: clip.vfx.map((v) => (vfxIds.includes(v.id) ? shift(v, action.deltaSec, total) : v)),
      };
    }

    case "moveTextToTrack": {
      const item = allTextItems(clip).find((i) => i.id === action.itemId);
      if (!item) return clip;
      return {
        ...clip,
        textTracks: clip.textTracks.map((t) => {
          if (t.id === action.trackId) return { ...t, items: [...t.items, item] };
          return { ...t, items: t.items.filter((i) => i.id !== action.itemId) };
        }),
      };
    }

    case "resizeItem": {
      const fit = <T extends { start: number; end: number }>(i: T): T => {
        if (action.edge === "start") {
          const start = clamp(action.timeSec, 0, i.end - MIN_DUR);
          return { ...i, start };
        }
        const end = clamp(action.timeSec, i.start + MIN_DUR, total);
        return { ...i, end };
      };
      const { kind, id } = action.sel;
      if (kind === "text") return mapTextItem(clip, id, fit);
      if (kind === "sticker")
        return { ...clip, stickers: clip.stickers.map((s) => (s.id === id ? fit(s) : s)) };
      if (kind === "vfx") return { ...clip, vfx: clip.vfx.map((v) => (v.id === id ? fit(v) : v)) };
      return clip;
    }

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
          i === segments.length - 1
            ? { ...s, transitionOut: null }
            : { ...s, transitionOut: s.transitionOut ?? "硬切" },
        ),
      };
    }

    case "setSegmentFilter":
      return {
        ...clip,
        segments: clip.segments.map((s) => (s.id === action.segId ? { ...s, filter: action.filterId } : s)),
      };

    case "setTransition":
      return {
        ...clip,
        segments: clip.segments.map((s, i) =>
          s.id === action.segId && i < clip.segments.length - 1
            ? { ...s, transitionOut: action.transition }
            : s,
        ),
      };

    case "addTextTrack": {
      const id = uid(`${clip.id}-tt`, clip.textTracks.map((t) => t.id));
      return { ...clip, textTracks: [...clip.textTracks, { id, kind: action.kind, items: [] }] };
    }

    case "removeTextTrack":
      if (clip.textTracks.length <= 1) return clip;
      return { ...clip, textTracks: clip.textTracks.filter((t) => t.id !== action.trackId) };

    case "addSticker": {
      const start = clamp(action.start, 0, Math.max(0, total - 2));
      const item: StickerItem = {
        id: uid(`${clip.id}-stk`, clip.stickers.map((s) => s.id)),
        assetId: action.assetId,
        start,
        end: Math.min(total, start + 2),
        x: 50,
        y: 50,
        scale: 100,
      };
      return { ...clip, stickers: [...clip.stickers, item] };
    }

    case "addVfx": {
      const start = clamp(action.start, 0, Math.max(0, total - 2));
      const item: VfxItem = {
        id: uid(`${clip.id}-vfx`, clip.vfx.map((v) => v.id)),
        effectId: action.effectId,
        start,
        end: Math.min(total, start + 2),
        text: "高光",
      };
      return { ...clip, vfx: [...clip.vfx, item] };
    }

    case "deleteSelection": {
      const ids = (kind: Selection["kind"]) =>
        action.selection.filter((s) => s.kind === kind).map((s) => s.id);
      const segIds = ids("segment");
      const textIds = ids("text");
      const stickerIds = ids("sticker");
      const vfxIds = ids("vfx");

      // Never delete the last remaining segment.
      const segments =
        segIds.length && clip.segments.length > segIds.length
          ? clip.segments.filter((s) => !segIds.includes(s.id))
          : clip.segments;

      const next: Clip = {
        ...clip,
        segments: segments.map((s, i) =>
          i === segments.length - 1 ? { ...s, transitionOut: null } : s,
        ),
        textTracks: clip.textTracks.map((t) => ({
          ...t,
          items: t.items.filter((i) => !textIds.includes(i.id)),
        })),
        stickers: clip.stickers.filter((s) => !stickerIds.includes(s.id)),
        vfx: clip.vfx.filter((v) => !vfxIds.includes(v.id)),
      };

      // Deleting segments shortens the cut: drop items that fell off the end, clamp the rest.
      const newTotal = next.segments.reduce((a, s) => a + segDur(s), 0);
      const fit = <T extends { start: number; end: number }>(items: T[]) =>
        items
          .filter((i) => i.start < newTotal)
          .map((i) => (i.end > newTotal ? { ...i, end: newTotal } : i))
          .filter((i) => i.end - i.start >= MIN_DUR);

      return {
        ...next,
        textTracks: next.textTracks.map((t) => ({ ...t, items: fit(t.items) })),
        stickers: fit(next.stickers),
        vfx: fit(next.vfx),
      };
    }
  }
}
