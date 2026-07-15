// TODO(api): GET /api/sessions/{id}/transcript and /api/sessions/{id}/comments.
// Local mock until those endpoints exist — shape mirrors the intended response.
export type Sentence = { start: number; end: number; text: string };
export type CommentEvent = { t: number; type: "chat" | "gift"; user: string; text: string; value?: number };

const MOCK_TRANSCRIPT: Sentence[] = [
  { start: 5, end: 8, text: "大家晚安，今天是週五深夜雜談抽獎場" },
  { start: 8, end: 12, text: "先來看看今天要抽什麼獎品" },
  { start: 30, end: 34, text: "這什麼超巨額抖內啦？！我真的不敢相信" },
  { start: 62, end: 66, text: "不是我真的手在抖你們看" },
  { start: 90, end: 95, text: "今天就是要寵粉懂不懂，全部都給我留下來" },
];

const MOCK_COMMENTS: CommentEvent[] = [
  { t: 30, type: "gift", user: "阿哲_大戶", text: "火箭 ×10", value: 3000 },
  { t: 31, type: "chat", user: "嵐嵐", text: "太真實了吧哈哈哈" },
  { t: 62, type: "chat", user: "小綿羊", text: "主播最棒！！！" },
  { t: 90, type: "gift", user: "老粉阿明", text: "城堡 ×1", value: 5000 },
  { t: 95, type: "chat", user: "新來的", text: "已追蹤＋開鈴鐺" },
];

export const useTranscript = (_sessionId: string | null): Sentence[] => MOCK_TRANSCRIPT;
export const useComments = (_sessionId: string | null): CommentEvent[] => MOCK_COMMENTS;
