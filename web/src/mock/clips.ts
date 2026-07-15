import type {
  Clip,
  FilterItem,
  StickerItem,
  TextItem,
  TextStyle,
  Track,
  VfxItem,
  VideoSegment,
} from "../types";
import { MOCK_SESSIONS } from "./sessions";
import { STICKER_ASSETS, VFX_ASSETS } from "./assets";

// TODO(api): replace with GET /api/sessions/{id} (EDL) — mock data until the contract lands

const CLIP_TITLES = [
  "抖內暴衝的那三分鐘",
  "全場笑到斷氣的翻車現場",
  "淚崩告白：謝謝你們還在",
];

/** Top big-title headline (y≈12), shown once at the start of each clip. One per CLIP_TITLES entry. */
const HEADLINES: { text: string; start: number; length: number; color: string }[] = [
  { text: "抖內暴衝現場直擊", start: 2, length: 2, color: "#a855f7" }, // highlights "暴衝"
  { text: "全場真的笑到斷氣", start: 6, length: 2, color: "#f97316" }, // highlights "斷氣"
  { text: "謝謝你們一直都在", start: 0, length: 2, color: "#ec4899" }, // highlights "謝謝"
];

const CAPTION_STYLE: TextStyle = {
  templateId: null,
  fontFamily: "Noto Sans TC",
  fontSize: 15,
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

const HEADLINE_STYLE: TextStyle = {
  templateId: "biaoti-01-slide",
  fontFamily: "Noto Sans TC",
  fontSize: 46,
  color: "#ffffff",
  strokeWidth: 2,
  strokeColor: "#a855f7",
  shadow: true,
  align: "center",
  scale: 120,
  bold: false,
  italic: false,
  strikethrough: false,
  background: null,
};

const FANCY_STYLE: TextStyle = {
  templateId: null, // overridden per item with the seed's templateId
  fontFamily: "Noto Sans TC",
  fontSize: 34,
  // White fill + purple stroke reads clearly on dark footage (the old amber/black combo didn't).
  color: "#ffffff",
  strokeWidth: 2,
  strokeColor: "#a855f7",
  shadow: true,
  align: "center",
  scale: 110,
  bold: false,
  italic: false,
  strikethrough: false,
  background: null,
};

type SegSeed = {
  dur: number;
  filterId: string; // FilterAsset id
  score: number;
  signalLabel: string;
  trigUser: string;
  trigText: string;
  captions: string[]; // bottom-subtitle lines, one per ~1.5s of the segment
  fancyText: string | null; // floating fancy word
  templateId: string | null; // TextTemplate id for the fancy word
  stickerId: string | null;
};

const SEG_POOL: SegSeed[] = [
  { dur: 4.2, filterId: "color-01-cyber", score: 512, signalLabel: "打賞事件", trigUser: "阿哲_大戶", trigText: "火箭 ×10 送給主播！", captions: ["這什麼超巨額抖內啦？！", "我真的不敢相信"], fancyText: "暴衝！！", templateId: "baochong-03-rocket", stickerId: "st-rocket" },
  { dur: 3.6, filterId: "rhythm-01-shake", score: 388, signalLabel: "情緒尖峰", trigUser: "嵐嵐", trigText: "太真實了吧哈哈哈", captions: ["不是我真的手在抖你們看"], fancyText: "手在抖", templateId: "jingxia-01-zoom", stickerId: "st-shock" },
  { dur: 4.0, filterId: "color-02-cinema", score: 301, signalLabel: "留言暴衝", trigUser: "小綿羊", trigText: "主播最棒！！！", captions: ["今天就是要寵粉懂不懂", "全部都給我留下來"], fancyText: "寵粉時間", templateId: "jinju-02-fadeout", stickerId: "st-crown" },
  { dur: 3.4, filterId: "color-03-neon", score: 274, signalLabel: "留言洗版", trigUser: "路過的貓", trigText: "裝可愛實錘 www", captions: ["我沒有在裝可愛好嗎"], fancyText: "笑死", templateId: "baofxiao-01-slam", stickerId: "st-laugh" },
  { dur: 3.8, filterId: "mono-02-invert", score: 322, signalLabel: "互動高光", trigUser: "鍵盤俠退散", trigText: "這段太颯了吧", captions: ["黑粉都給我看好囉"], fancyText: "嗆爆", templateId: "chaofeng-08-stamp", stickerId: null },
  { dur: 4.6, filterId: "color-05-rainbow", score: 245, signalLabel: "合唱互動", trigUser: "K歌之王", trigText: "副歌來了！！", captions: ["來大家跟我一起唱起來", "副歌預備"], fancyText: "一起唱", templateId: "ktv-01-wipe", stickerId: "st-sparkle" },
  { dur: 4.4, filterId: "color-04-warm", score: 356, signalLabel: "情緒共鳴", trigUser: "老粉阿明", trigText: "跟你三年了嗚嗚", captions: ["謝謝你們一直都在陪我", "真的很謝謝"], fancyText: "淚目", templateId: "jinju-06-typewriter", stickerId: "st-cry" },
  { dur: 3.8, filterId: "beauty-01-soft", score: 210, signalLabel: "行動呼籲", trigUser: "新來的", trigText: "已追蹤＋開鈴鐺", captions: ["記得幫我追蹤開通知喔"], fancyText: "追起來", templateId: "biaoti-01-slide", stickerId: "st-follow" },
  { dur: 4.1, filterId: "color-01-cyber", score: 289, signalLabel: "同接飆升", trigUser: "電競魂", trigText: "這操作我服了", captions: ["我自己都不知道我怎麼過的"], fancyText: "這也行？", templateId: "retie-05-speedline", stickerId: "st-fire" },
  { dur: 3.2, filterId: "mono-03-vhs", score: 168, signalLabel: "留言驟降", trigUser: "沉默的大多數", trigText: "我在我在", captions: ["怎麼都沒人講話啦"], fancyText: "尷尬…", templateId: "ganga-02-crow", stickerId: null },
];

const TRANSITION_CYCLE = ["硬切", "淡入淡出", "白閃", "推移"];

/** Fixed picks so every clip gets 2-3 vfx items and 2-3 sticker items, regardless of segCount (3/4/5). */
function pickIndices(segCount: number, variant: "vfx" | "sticker"): number[] {
  if (segCount <= 3) return variant === "vfx" ? [0, 2] : [1, 2];
  if (segCount === 4) return variant === "vfx" ? [0, 2, 3] : [0, 1, 3];
  return variant === "vfx" ? [0, 2, 4] : [1, 3, 4];
}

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
      transitionOut: k === segCount - 1 ? null : TRANSITION_CYCLE[(k + ci) % TRANSITION_CYCLE.length],
      score: seed.score,
      signalLabel: seed.signalLabel,
      trigUser: seed.trigUser,
      trigText: seed.trigText,
    }));

    // Lay track items onto the FINISHED timeline, segment by segment.
    // Three separate text tracks so nothing overlaps on one track: the big-title headline, the
    // bottom subtitles, and the floating fancy word each get their own lane (剪映-style stacking).
    const headlineItems: TextItem[] = [];
    const captionItems: TextItem[] = [];
    const fancyItems: TextItem[] = [];
    const stickerItems: StickerItem[] = [];
    const vfxItems: VfxItem[] = [];
    const filterItems: FilterItem[] = [];
    const vfxIdxs = pickIndices(segCount, "vfx");
    const stickerIdxs = pickIndices(segCount, "sticker");
    let acc = 0;

    seeds.forEach((seed, k) => {
      const segStart = acc;
      const segDur = seed.dur;
      acc += segDur;

      // Top big-title headline: one per clip, first segment only, y≈12.
      if (k === 0) {
        const headline = HEADLINES[ci];
        headlineItems.push({
          id: `${clipId}-headline`,
          kind: "text",
          text: headline.text,
          x: 50,
          y: 12,
          style: { ...HEADLINE_STYLE },
          spans: [{ start: headline.start, length: headline.length, style: { color: headline.color } }],
          start: +(segStart + 0.1).toFixed(2),
          end: +(segStart + Math.min(segDur - 0.1, 3)).toFixed(2),
        });
      }

      // Bottom subtitle: plain positioning, y≈82.
      const lineDur = segDur / seed.captions.length;
      seed.captions.forEach((text, li) => {
        captionItems.push({
          id: `${clipId}-cap${k + 1}-${li + 1}`,
          kind: "text",
          text,
          x: 50,
          y: 82,
          style: { ...CAPTION_STYLE },
          spans: [],
          start: +(segStart + li * lineDur + 0.1).toFixed(2),
          end: +(segStart + (li + 1) * lineDur - 0.1).toFixed(2),
        });
      });

      // Floating fancy word: position drifts per segment, carries a template.
      if (seed.fancyText) {
        fancyItems.push({
          id: `${clipId}-fan${k + 1}`,
          kind: "text",
          text: seed.fancyText,
          x: 15 + ((k * 29) % 65),
          y: 20 + ((k * 19) % 45),
          style: { ...FANCY_STYLE, templateId: seed.templateId },
          spans: [],
          start: +(segStart + 0.3).toFixed(2),
          end: +(segStart + Math.min(segDur - 0.3, 2.2)).toFixed(2),
        });
      }

      // Filter track: one block per segment, aligned to the segment span.
      filterItems.push({
        id: `${clipId}-flt${k + 1}`,
        kind: "filter",
        filterId: seed.filterId,
        start: +segStart.toFixed(2),
        end: +(segStart + segDur).toFixed(2),
      });

      // Screen-effect track: only on the picked segments (2-3 per clip).
      if (vfxIdxs.includes(k)) {
        const vfxAsset = VFX_ASSETS[(si + ci + k) % VFX_ASSETS.length];
        vfxItems.push({
          id: `${clipId}-vfx${k + 1}`,
          kind: "vfx",
          effectId: vfxAsset.id,
          intensity: 90 + ((k * 13) % 40),
          start: +(segStart + 0.2).toFixed(2),
          end: +(segStart + Math.min(segDur - 0.2, 2.5)).toFixed(2),
        });
      }

      // Sticker track: only on the picked segments (2-3 per clip). Fall back to a
      // rotating default asset when the seed has no sticker of its own, so the
      // count stays reliably at 2-3 regardless of which segments got picked.
      if (stickerIdxs.includes(k)) {
        const assetId = seed.stickerId ?? STICKER_ASSETS[(si + ci + k) % STICKER_ASSETS.length].id;
        stickerItems.push({
          id: `${clipId}-stk${k + 1}`,
          kind: "sticker",
          assetId,
          start: +(segStart + 0.5).toFixed(2),
          end: +(segStart + Math.min(segDur - 0.2, 2.0)).toFixed(2),
          x: 20 + ((k * 17) % 60),
          y: 25 + ((k * 23) % 40),
          scale: 100,
        });
      }
    });

    const tracks: Track[] = [
      { id: `${clipId}-tk-caption`, kind: "text", hidden: false, locked: false, items: captionItems },
      { id: `${clipId}-tk-headline`, kind: "text", hidden: false, locked: false, items: headlineItems },
      { id: `${clipId}-tk-fancy`, kind: "text", hidden: false, locked: false, items: fancyItems },
      { id: `${clipId}-tk-sticker`, kind: "sticker", hidden: false, locked: false, items: stickerItems },
      { id: `${clipId}-tk-vfx`, kind: "vfx", hidden: false, locked: false, items: vfxItems },
      { id: `${clipId}-tk-filter`, kind: "filter", hidden: false, locked: false, items: filterItems },
    ];

    return { id: clipId, sessionId: session.id, title, coverAt: null, segments, tracks };
  }),
);

export const clipsOf = (sessionId: string) => MOCK_CLIPS.filter((c) => c.sessionId === sessionId);

export const findClip = (id: string) => MOCK_CLIPS.find((c) => c.id === id);
