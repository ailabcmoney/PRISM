import type { Clip, Segment } from "../types";
import { MOCK_SESSIONS } from "./sessions";

// TODO(api): replace with GET /api/sessions/{id} (clips + segments) — mock data until the contract lands

const CLIP_TITLES = [
  "抖內暴衝的那三分鐘",
  "全場笑到斷氣的翻車現場",
  "淚崩告白：謝謝你們還在",
];

const SEG_POOL: Omit<Segment, "id">[] = [
  { tag: "💎 打賞暴衝", punch: "暴衝！！", dur: 4.2, subtitle: "這什麼超巨額抖內啦？！", effect: "暴衝計數", filter: "賽博青橙", dx: 0, dy: -70, scale: 118, score: 512, signalLabel: "打賞事件", trigUser: "阿哲_大戶", trigText: "火箭 ×10 送給主播！" },
  { tag: "😱 名場面", punch: "手在抖", dur: 3.6, subtitle: "不是我真的手在抖你們看", effect: "驚嚇衝擊", filter: "震屏節奏", dx: 0, dy: 0, scale: 104, score: 388, signalLabel: "情緒尖峰", trigUser: "嵐嵐", trigText: "太真實了吧哈哈哈" },
  { tag: "🔥 金句", punch: "寵粉時間", dur: 4.0, subtitle: "今天就是要寵粉懂不懂", effect: "金句抽暗", filter: "電影暗調", dx: 0, dy: 90, scale: 100, score: 301, signalLabel: "留言暴衝", trigUser: "小綿羊", trigText: "主播最棒！！！" },
  { tag: "😂 玩梗", punch: "笑死", dur: 3.4, subtitle: "我沒有在裝可愛好嗎", effect: "爆笑大字報", filter: "夜店霓虹", dx: 0, dy: -40, scale: 110, score: 274, signalLabel: "留言洗版", trigUser: "路過的貓", trigText: "裝可愛實錘 www" },
  { tag: "🎯 嗆爆", punch: "嗆爆", dur: 3.8, subtitle: "黑粉都給我看好囉", effect: "嘲諷吐槽", filter: "負片衝擊", dx: 0, dy: 0, scale: 100, score: 322, signalLabel: "互動高光", trigUser: "鍵盤俠退散", trigText: "這段太颯了吧" },
  { tag: "🎤 KTV", punch: "一起唱", dur: 4.6, subtitle: "來大家跟我一起唱起來", effect: "KTV逐字", filter: "彩虹", dx: 0, dy: 95, scale: 100, score: 245, signalLabel: "合唱互動", trigUser: "K歌之王", trigText: "副歌來了！！" },
  { tag: "💛 圈粉", punch: "淚目", dur: 4.4, subtitle: "謝謝你們一直都在陪我", effect: "金句抽暗", filter: "膠片暖", dx: 0, dy: 70, scale: 100, score: 356, signalLabel: "情緒共鳴", trigUser: "老粉阿明", trigText: "跟你三年了嗚嗚" },
  { tag: "📣 召集令", punch: "追起來", dur: 3.8, subtitle: "記得幫我追蹤開通知喔", effect: "開場標題", filter: "柔光美顏", dx: 0, dy: -30, scale: 104, score: 210, signalLabel: "行動呼籲", trigUser: "新來的", trigText: "已追蹤＋開鈴鐺" },
  { tag: "🕹 神操作", punch: "這也行？", dur: 4.1, subtitle: "我自己都不知道我怎麼過的", effect: "熱血賽事", filter: "賽博青橙", dx: 0, dy: 40, scale: 108, score: 289, signalLabel: "同接飆升", trigUser: "電競魂", trigText: "這操作我服了" },
  { tag: "🫠 冷場", punch: "尷尬…", dur: 3.2, subtitle: "怎麼都沒人講話啦", effect: "尷尬冷場", filter: "復古VHS", dx: 0, dy: -20, scale: 96, score: 168, signalLabel: "留言驟降", trigUser: "沉默的大多數", trigText: "我在我在" },
];

/** 3 candidate clips per session; 3-5 segments each, rotated out of SEG_POOL. */
export const MOCK_CLIPS: Clip[] = MOCK_SESSIONS.flatMap((session, si) =>
  CLIP_TITLES.map((title, ci) => {
    const segCount = 3 + ((si + ci) % 3); // 3, 4 or 5
    const segments: Segment[] = Array.from({ length: segCount }, (_, k) => {
      const seed = SEG_POOL[(ci * 3 + si + k) % SEG_POOL.length];
      return { ...seed, id: `${session.id}-c${ci + 1}-${k + 1}` };
    });
    return { id: `${session.id}-c${ci + 1}`, sessionId: session.id, title, segments };
  }),
);

export const clipsOf = (sessionId: string) => MOCK_CLIPS.filter((c) => c.sessionId === sessionId);

export const findClip = (id: string) => MOCK_CLIPS.find((c) => c.id === id);

