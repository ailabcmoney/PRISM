export type Streamer = {
  id: string; // 7-digit numeric, per the 浪 live rule
  name: string;
  contract: "簽約" | "非簽約";
  rookie: boolean;
  skills: string[];
};

/** A raw live-stream recording. The editor's "來源直播" stats come from here. */
export type Session = {
  id: string;
  streamerId: string;
  title: string;
  durationSec: number;
  commentCount: number;
  giftCount: number;
  highlightCount: number;
};

/** One AI-generated candidate cut. All item times below are seconds on the FINISHED timeline. */
export type Clip = {
  id: string;
  sessionId: string;
  title: string;
  coverAt: number | null; // cover frame, seconds on the finished timeline
  segments: VideoSegment[]; // the video track
  tracks: Track[]; // every other track, top-to-bottom as they stack on screen
  // TODO(api): backend to add these on /api/sessions/{id}/clips
  tags?: string[]; // AI-generated tags
  reason?: string; // AI selection reason
};

export type VideoSegment = {
  id: string;
  srcStart: number; // in-point in the source stream
  srcEnd: number; // out-point in the source stream
  transitionOut: string | null; // transition into the next segment; null on the last
  score: number;
  signalLabel: string;
  trigUser: string;
  trigText: string;
};

export type TrackKind = "text" | "sticker" | "vfx" | "filter";

export type Track = {
  id: string;
  kind: TrackKind;
  hidden: boolean; // eye toggle: preview skips it, data is kept
  locked: boolean; // lock toggle: its items cannot be selected, dragged or deleted
  items: TrackItem[];
};

type ItemBase = { id: string; start: number; end: number }; // finished-timeline seconds

export type TextItem = ItemBase & {
  kind: "text";
  text: string;
  x: number; // 0..100, percent of preview width (center point)
  y: number; // 0..100, percent of preview height (center point)
  style: TextStyle;
  spans: TextSpan[]; // per-sentence highlighted ranges (重點字)
};

export type TextStyle = {
  templateId: string | null; // fancy-word template; null = plain text
  fontFamily: string;
  fontSize: number;
  color: string;
  strokeWidth: number;
  strokeColor: string;
  shadow: boolean;
  align: "left" | "center" | "right";
  scale: number; // 40..150
  bold: boolean;
  italic: boolean;
  strikethrough: boolean;
  background: string | null; // solid box behind the text; null = none
};

/** A styled character range within one text item. `style` overrides only character-level fields
 * (color / bold / italic / strikethrough / strokeWidth / strokeColor / background); item-level
 * fields (align / scale / templateId / fontFamily / fontSize) in the patch are ignored at render. */
export type TextSpan = { start: number; length: number; style: Partial<TextStyle> };

export type StickerItem = ItemBase & {
  kind: "sticker";
  assetId: string;
  x: number;
  y: number;
  scale: number; // 40..150
};

export type VfxItem = ItemBase & { kind: "vfx"; effectId: string; intensity: number }; // 40..150
export type FilterItem = ItemBase & { kind: "filter"; filterId: string };

export type TrackItem = TextItem | StickerItem | VfxItem | FilterItem;

export type Selection = { trackId: string; itemId: string } | { trackId: "video"; itemId: string };

/** Asset catalogs. `thumbnailUrl` is a backend-served preview image (/assets/...); optional so
 * a catalog entry without one falls back to AssetThumb's placeholder glyph. */
export type StickerAsset = { id: string; name: string; category: string; thumbnailUrl?: string };
export type VfxAsset = { id: string; name: string; category: string; thumbnailUrl?: string };
export type FilterAsset = {
  id: string;
  family: string;
  name: string;
  vf: string; // ffmpeg filter string, for the backend
  cssFilter: string; // preview approximation
  tint: string;
  thumbnailUrl?: string;
};
export type TextTemplate = {
  id: string;
  name: string;
  family: string;
  colorTag: string;
  thumbnailUrl?: string;
};
