import type { Clip, StickerItem, TextItem, TextTrack, VfxItem, VideoSegment } from "../types";
import { MOCK_SESSIONS } from "./sessions";

// TODO(api): replace with GET /api/sessions/{id} (EDL) — mock data until the contract lands

const CLIP_TITLES = [
  "抖內暴衝的那三分鐘",
  "全場笑到斷氣的翻車現場",
  "淚崩告白：謝謝你們還在",
];

const DEFAULT_SUBTITLE_STYLE = {
  fontFamily: "Noto Sans TC",
  fontSize: 15,
  color: "#ffffff",
  strokeWidth: 0,
  strokeColor: "#000000",
  shadow: true,
  align: "center" as const,
  dx: 0,
  dy: 0,
  scale: 100,
};

const DEFAULT_FANCY_STYLE = {
  fontFamily: "Noto Sans TC",
  fontSize: 46,
  color: "#ffffff",
  strokeWidth: 2,
  strokeColor: "#a855f7",
  shadow: true,
  align: "center" as const,
  dx: 0,
  dy: -60,
  scale: 110,
};

type SegSeed = {
  dur: number;
  filter: string;
  score: number;
  signalLabel: string;
  trigUser: string;
  trigText: string;
  subtitles: string[]; // one line per ~1.5s of the segment
  fancy: string | null;
  fx: string | null; // FxAsset id
  sticker: string | null; // StickerAsset id
};

const SEG_POOL: SegSeed[] = [
  { dur: 4.2, filter: "color-01-cyber", score: 512, signalLabel: "打賞事件", trigUser: "阿哲_大戶", trigText: "火箭 ×10 送給主播！", subtitles: ["這什麼超巨額抖內啦？！", "我真的不敢相信"], fancy: "暴衝！！", fx: "baochong-03-rocket", sticker: "st-rocket" },
  { dur: 3.6, filter: "rhythm-01-shake", score: 388, signalLabel: "情緒尖峰", trigUser: "嵐嵐", trigText: "太真實了吧哈哈哈", subtitles: ["不是我真的手在抖你們看"], fancy: "手在抖", fx: "jingxia-01-zoom", sticker: "st-shock" },
  { dur: 4.0, filter: "color-02-cinema", score: 301, signalLabel: "留言暴衝", trigUser: "小綿羊", trigText: "主播最棒！！！", subtitles: ["今天就是要寵粉懂不懂", "全部都給我留下來"], fancy: "寵粉時間", fx: "jinju-02-fadeout", sticker: "st-crown" },
  { dur: 3.4, filter: "color-03-neon", score: 274, signalLabel: "留言洗版", trigUser: "路過的貓", trigText: "裝可愛實錘 www", subtitles: ["我沒有在裝可愛好嗎"], fancy: "笑死", fx: "baofxiao-01-slam", sticker: "st-laugh" },
  { dur: 3.8, filter: "mono-02-invert", score: 322, signalLabel: "互動高光", trigUser: "鍵盤俠退散", trigText: "這段太颯了吧", subtitles: ["黑粉都給我看好囉"], fancy: "嗆爆", fx: "chaofeng-08-stamp", sticker: null },
  { dur: 4.6, filter: "color-05-rainbow", score: 245, signalLabel: "合唱互動", trigUser: "K歌之王", trigText: "副歌來了！！", subtitles: ["來大家跟我一起唱起來", "副歌預備"], fancy: "一起唱", fx: "ktv-01-wipe", sticker: "st-sparkle" },
  { dur: 4.4, filter: "color-04-warm", score: 356, signalLabel: "情緒共鳴", trigUser: "老粉阿明", trigText: "跟你三年了嗚嗚", subtitles: ["謝謝你們一直都在陪我", "真的很謝謝"], fancy: "淚目", fx: "jinju-06-typewriter", sticker: "st-cry" },
  { dur: 3.8, filter: "beauty-01-soft", score: 210, signalLabel: "行動呼籲", trigUser: "新來的", trigText: "已追蹤＋開鈴鐺", subtitles: ["記得幫我追蹤開通知喔"], fancy: "追起來", fx: "biaoti-01-slide", sticker: "st-follow" },
  { dur: 4.1, filter: "color-01-cyber", score: 289, signalLabel: "同接飆升", trigUser: "電競魂", trigText: "這操作我服了", subtitles: ["我自己都不知道我怎麼過的"], fancy: "這也行？", fx: "retie-05-speedline", sticker: "st-fire" },
  { dur: 3.2, filter: "mono-03-vhs", score: 168, signalLabel: "留言驟降", trigUser: "沉默的大多數", trigText: "我在我在", subtitles: ["怎麼都沒人講話啦"], fancy: "尷尬…", fx: "ganga-02-crow", sticker: null },
];

const TRANSITION_CYCLE = ["硬切", "淡入淡出", "白閃", "推移"];

/** 3 candidate clips per session; 3-5 segments each, rotated out of SEG_POOL. */
export const MOCK_CLIPS: Clip[] = MOCK_SESSIONS.flatMap((session, si) =>
  CLIP_TITLES.map((title, ci) => {
    const clipId = `${session.id}-c${ci + 1}`;
    const segCount = 3 + ((si + ci) % 3); // 3, 4 or 5
    const seeds = Array.from({ length: segCount }, (_, k) => SEG_POOL[(ci * 3 + si + k) % SEG_POOL.length]);

    const segments: VideoSegment[] = seeds.map((seed, k) => ({
      id: `${clipId}-s${k + 1}`,
      srcStart: 120 + k * 90,
      srcEnd: 120 + k * 90 + seed.dur,
      filter: seed.filter,
      transitionOut: k === segCount - 1 ? null : TRANSITION_CYCLE[(k + ci) % TRANSITION_CYCLE.length],
      score: seed.score,
      signalLabel: seed.signalLabel,
      trigUser: seed.trigUser,
      trigText: seed.trigText,
    }));

    // Lay text / sticker / vfx items onto the FINISHED timeline, segment by segment.
    const subtitles: TextItem[] = [];
    const fancy: TextItem[] = [];
    const stickers: StickerItem[] = [];
    const vfx: VfxItem[] = [];
    let acc = 0;

    seeds.forEach((seed, k) => {
      const segStart = acc;
      const segDur = seed.dur;
      acc += segDur;

      const lineDur = segDur / seed.subtitles.length;
      seed.subtitles.forEach((text, li) => {
        subtitles.push({
          id: `${clipId}-sub${k + 1}-${li + 1}`,
          text,
          start: +(segStart + li * lineDur + 0.1).toFixed(2),
          end: +(segStart + (li + 1) * lineDur - 0.1).toFixed(2),
          style: { ...DEFAULT_SUBTITLE_STYLE },
        });
      });

      if (seed.fancy) {
        fancy.push({
          id: `${clipId}-fan${k + 1}`,
          text: seed.fancy,
          start: +(segStart + 0.3).toFixed(2),
          end: +(segStart + Math.min(segDur - 0.3, 2.2)).toFixed(2),
          style: { ...DEFAULT_FANCY_STYLE },
        });
      }

      if (seed.fx) {
        vfx.push({
          id: `${clipId}-vfx${k + 1}`,
          effectId: seed.fx,
          start: +(segStart + 0.2).toFixed(2),
          end: +(segStart + Math.min(segDur - 0.2, 2.5)).toFixed(2),
          text: seed.fancy ?? "高光",
        });
      }

      if (seed.sticker) {
        stickers.push({
          id: `${clipId}-stk${k + 1}`,
          assetId: seed.sticker,
          start: +(segStart + 0.5).toFixed(2),
          end: +(segStart + Math.min(segDur - 0.2, 2.0)).toFixed(2),
          x: 20 + ((k * 17) % 60),
          y: 25 + ((k * 23) % 40),
          scale: 100,
        });
      }
    });

    const textTracks: TextTrack[] = [
      { id: `${clipId}-tt1`, kind: "subtitle", items: subtitles },
      { id: `${clipId}-tt2`, kind: "fancy", items: fancy },
    ];

    return { id: clipId, sessionId: session.id, title, segments, textTracks, stickers, vfx };
  }),
);

export const clipsOf = (sessionId: string) => MOCK_CLIPS.filter((c) => c.sessionId === sessionId);

export const findClip = (id: string) => MOCK_CLIPS.find((c) => c.id === id);
