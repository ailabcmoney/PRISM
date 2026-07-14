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

/** One AI-generated candidate cut of a session. */
export type Clip = {
  id: string;
  sessionId: string;
  title: string;
  segments: Segment[];
};

export type Segment = {
  id: string;
  tag: string;
  punch: string; // big on-screen effect text
  dur: number; // seconds
  subtitle: string;
  effect: string;
  filter: string;
  dx: number;
  dy: number;
  scale: number;
  score: number;
  signalLabel: string;
  trigUser: string;
  trigText: string;
};
