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
  segments: VideoSegment[];
  textTracks: TextTrack[];
  stickers: StickerItem[];
  vfx: VfxItem[];
};

export type VideoSegment = {
  id: string;
  srcStart: number; // in-point in the source stream
  srcEnd: number; // out-point in the source stream
  filter: string; // FilterAsset id
  transitionOut: string | null; // transition to the next segment; null on the last one
  score: number;
  signalLabel: string;
  trigUser: string;
  trigText: string;
};

export type TextTrack = {
  id: string;
  kind: "subtitle" | "fancy";
  items: TextItem[];
};

export type TextItem = {
  id: string;
  text: string;
  start: number;
  end: number;
  style: TextStyle;
};

export type TextStyle = {
  fontFamily: string;
  fontSize: number;
  color: string;
  strokeWidth: number;
  strokeColor: string;
  shadow: boolean;
  align: "left" | "center" | "right";
  dx: number; // -400..400
  dy: number; // -400..400
  scale: number; // 40..150
};

export type StickerItem = {
  id: string;
  assetId: string;
  start: number;
  end: number;
  x: number; // 0..100, percent of the preview width
  y: number; // 0..100, percent of the preview height
  scale: number; // 40..150
};

export type VfxItem = {
  id: string;
  effectId: string; // FxAsset id
  start: number;
  end: number;
  text: string;
};

/** Asset library, shaped after dcut's GET /catalog. */
export type FxAsset = { id: string; family: string; name: string; motion: string[] };
export type FilterAsset = {
  id: string;
  family: string;
  name: string;
  vf: string; // ffmpeg filter string, for the backend
  cssFilter: string; // preview-only approximation
  tint: string; // full-bleed overlay, mix-blend-mode: screen
};
export type StickerAsset = { id: string; name: string; category: string };

/** What is currently selected on the timeline. Multiple items may be selected at once. */
export type SelKind = "segment" | "text" | "sticker" | "vfx";
export type Selection = { kind: SelKind; id: string };
