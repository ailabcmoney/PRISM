// Single source of truth for backend API contract types.
// Field names are camelCase to match the backend's to_camel alias output.
// Verified against contracts/openapi/prism-backend-v1.json.

export type Streamer = {
  id: string; // 7-digit numeric, per the 浪 live rule
  name: string;
  contract: string; // e.g. "簽約" / "非簽約"; kept as string to match the contract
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
  tags?: string[]; // AI-generated tags (contract: optional, backend to populate)
  reason?: string; // AI selection reason (contract: optional, backend to populate)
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

/** Asset catalogs. `thumbnailUrl`/`imageUrl`/`source`/`needsOverlay` are required in the
 * contract but kept optional here: the offline mock omits them and no consumer requires them. */
export type StickerAsset = {
  id: string;
  name: string;
  category: string;
  thumbnailUrl?: string;
  imageUrl?: string;
  source?: string;
};
export type VfxAsset = { id: string; name: string; category: string; thumbnailUrl?: string; needsOverlay?: boolean };
export type FilterAsset = {
  id: string;
  family: string;
  name: string;
  vf: string; // ffmpeg filter string, for the backend
  cssFilter: string; // preview approximation
  tint: string;
  thumbnailUrl?: string;
  needsOverlay?: boolean;
};
export type TextTemplate = {
  id: string;
  name: string;
  family: string;
  colorTag: string;
  thumbnailUrl?: string;
  fontColor: string;
  strokeColor: string;
  strokeWidth: number;
  shadowColor: string | null;
};

/** GET /api/catalogs payload. */
export type Catalogs = {
  textTemplates: TextTemplate[];
  filters: FilterAsset[];
  stickers: StickerAsset[];
  vfx: VfxAsset[];
};

/** GET /api/jobs/{id} — process/render job status. */
export type Job = {
  id: string;
  sessionId: string;
  kind: "process" | "render";
  status: "queued" | "running" | "done" | "error";
  clipId?: string | null;
  progress?: number;
  detail?: string;
  error?: string;
  warnings?: string[];
};
