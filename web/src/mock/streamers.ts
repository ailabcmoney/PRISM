import type { Streamer } from "../types";

// TODO(api): replace with GET /api/streamers — mock data until the contract lands

/** 浪 live account id rule: take the first 7 digits of a uuid4's integer form. */
export function genLiveId(): string {
  const hex = crypto.randomUUID().replace(/-/g, "");
  return BigInt(`0x${hex}`).toString().slice(0, 7);
}

export const MOCK_STREAMERS: Streamer[] = [
  { id: genLiveId(), name: "小魚 Yuki", contract: "簽約", rookie: false, skills: ["唱歌", "聊天"] },
  { id: genLiveId(), name: "妍妍Yani", contract: "簽約", rookie: false, skills: ["聊天", "遊戲"] },
  { id: genLiveId(), name: "栗栗兒Sylvia", contract: "簽約", rookie: false, skills: ["唱歌"] },
  { id: genLiveId(), name: "小鹿Lulu", contract: "非簽約", rookie: true, skills: ["聊天"] },
  { id: genLiveId(), name: "阿樂Ale", contract: "非簽約", rookie: false, skills: ["遊戲", "聊天"] },
  { id: genLiveId(), name: "緋彤", contract: "非簽約", rookie: true, skills: [] },
];
