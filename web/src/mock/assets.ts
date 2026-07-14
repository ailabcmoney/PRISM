import type { FilterAsset, FxAsset, StickerAsset } from "../types";

// TODO(api): replace with GET /catalog (dcut) — effects + filters; stickers have no dcut catalog yet

/** dcut fx families (10). Each family here carries a few variants, not the full 100. */
export const FX_ASSETS: FxAsset[] = [
  { id: "baofxiao-01-slam", family: "baofxiao", name: "爆笑大字報·砸落", motion: ["slam"] },
  { id: "baofxiao-02-bounce", family: "baofxiao", name: "爆笑大字報·彈跳", motion: ["bounce"] },
  { id: "baofxiao-04-shake", family: "baofxiao", name: "爆笑大字報·抖動", motion: ["shake"] },
  { id: "baochong-01-count", family: "baochong", name: "暴衝計數·連擊數字", motion: ["count"] },
  { id: "baochong-03-rocket", family: "baochong", name: "暴衝計數·火箭噴發", motion: ["rocket"] },
  { id: "baochong-07-firework", family: "baochong", name: "暴衝計數·煙火", motion: ["firework"] },
  { id: "jingxia-01-zoom", family: "jingxia", name: "驚嚇衝擊·爆縮", motion: ["zoom"] },
  { id: "jingxia-05-glitch", family: "jingxia", name: "驚嚇衝擊·雜訊", motion: ["glitch"] },
  { id: "jinju-02-fadeout", family: "jinju", name: "金句抽暗·壓暗", motion: ["fadeout"] },
  { id: "jinju-06-typewriter", family: "jinju", name: "金句抽暗·打字機", motion: ["typewriter"] },
  { id: "chaofeng-03-strike", family: "chaofeng", name: "嘲諷吐槽·刪除線", motion: ["strike"] },
  { id: "chaofeng-08-stamp", family: "chaofeng", name: "嘲諷吐槽·蓋章", motion: ["stamp"] },
  { id: "ktv-01-wipe", family: "ktv", name: "KTV逐字·掃色", motion: ["wipe"] },
  { id: "ktv-06-ktvball", family: "ktv", name: "KTV逐字·卡拉球跳", motion: ["ktvball"] },
  { id: "retie-02-flame", family: "retie", name: "熱血賽事·火焰", motion: ["flame"] },
  { id: "retie-05-speedline", family: "retie", name: "熱血賽事·速度線", motion: ["speedline"] },
  { id: "biaoti-01-slide", family: "biaoti", name: "開場標題·滑入", motion: ["slide"] },
  { id: "biaoti-04-split", family: "biaoti", name: "開場標題·分割", motion: ["split"] },
  { id: "ganga-02-crow", family: "ganga", name: "尷尬冷場·烏鴉飛過", motion: ["crow"] },
  { id: "xuannian-03-countdown", family: "xuannian", name: "懸念倒數·倒數", motion: ["countdown"] },
];

export const FX_FAMILY_LABEL: Record<string, string> = {
  baofxiao: "爆笑大字報",
  baochong: "暴衝計數",
  jingxia: "驚嚇衝擊",
  jinju: "金句抽暗",
  chaofeng: "嘲諷吐槽",
  ktv: "KTV逐字",
  retie: "熱血賽事",
  biaoti: "開場標題",
  ganga: "尷尬冷場",
  xuannian: "懸念倒數",
};

/** vf = ffmpeg string (for the backend); cssFilter + tint = preview approximation. */
export const FILTER_ASSETS: FilterAsset[] = [
  { id: "color-01-cyber", family: "color", name: "賽博青橙", vf: "eq=saturation=1.5:contrast=1.08,hue=h=-8", cssFilter: "saturate(1.5) contrast(1.08) hue-rotate(-8deg)", tint: "linear-gradient(120deg,rgba(0,150,255,.30),rgba(255,130,40,.30))" },
  { id: "color-02-cinema", family: "color", name: "電影暗調", vf: "eq=contrast=1.15:brightness=-0.06:saturation=0.9", cssFilter: "contrast(1.15) brightness(.85) saturate(.9)", tint: "linear-gradient(0deg,rgba(20,20,55,.40),transparent)" },
  { id: "color-03-neon", family: "color", name: "夜店霓虹", vf: "eq=saturation=1.8:contrast=1.1", cssFilter: "saturate(1.8) contrast(1.1)", tint: "linear-gradient(120deg,rgba(255,0,170,.34),rgba(0,210,255,.30))" },
  { id: "color-04-warm", family: "color", name: "膠片暖", vf: "curves=preset=vintage,eq=saturation=1.2", cssFilter: "sepia(.35) saturate(1.2) brightness(1.03)", tint: "linear-gradient(0deg,rgba(255,160,70,.30),transparent)" },
  { id: "color-05-rainbow", family: "color", name: "彩虹", vf: "eq=saturation=1.7,hue=h=18", cssFilter: "saturate(1.7) hue-rotate(18deg)", tint: "linear-gradient(120deg,rgba(255,80,80,.24),rgba(80,255,180,.20),rgba(120,120,255,.24))" },
  { id: "mono-01-bw", family: "mono", name: "黑白高反差", vf: "hue=s=0,eq=contrast=1.28", cssFilter: "grayscale(1) contrast(1.28)", tint: "linear-gradient(0deg,rgba(140,140,140,.30),transparent)" },
  { id: "mono-02-invert", family: "mono", name: "負片衝擊", vf: "negate", cssFilter: "invert(1) hue-rotate(180deg)", tint: "linear-gradient(0deg,rgba(120,0,120,.30),rgba(0,120,120,.22))" },
  { id: "mono-03-vhs", family: "mono", name: "復古VHS", vf: "curves=preset=vintage,noise=alls=8", cssFilter: "saturate(1.2) contrast(.95) sepia(.2)", tint: "linear-gradient(0deg,rgba(120,90,60,.30),transparent)" },
  { id: "beauty-01-soft", family: "beauty", name: "柔光美顏", vf: "eq=brightness=0.03:saturation=1.05", cssFilter: "brightness(1.08) saturate(1.05)", tint: "linear-gradient(0deg,rgba(255,200,210,.26),transparent)" },
  { id: "rhythm-01-shake", family: "rhythm", name: "震屏節奏", vf: "eq=contrast=1.2:saturation=1.3", cssFilter: "contrast(1.2) saturate(1.3)", tint: "linear-gradient(120deg,rgba(255,80,80,.24),rgba(120,120,255,.24))" },
];

export const FILTER_FAMILY_LABEL: Record<string, string> = {
  color: "色調",
  mono: "黑白／反轉",
  beauty: "美顏",
  rhythm: "節奏",
};

// TODO(api): replace with GET /api/assets?kind=sticker (ailab) — dcut has no sticker catalog
export const STICKER_ASSETS: StickerAsset[] = [
  { id: "st-heart", name: "愛心", category: "情緒" },
  { id: "st-cry", name: "淚目", category: "情緒" },
  { id: "st-laugh", name: "笑到噴淚", category: "情緒" },
  { id: "st-shock", name: "震驚", category: "情緒" },
  { id: "st-gift", name: "禮物盒", category: "打賞" },
  { id: "st-rocket", name: "火箭", category: "打賞" },
  { id: "st-coin", name: "金幣", category: "打賞" },
  { id: "st-crown", name: "皇冠", category: "打賞" },
  { id: "st-arrow", name: "指向箭頭", category: "指引" },
  { id: "st-follow", name: "追蹤鈴鐺", category: "指引" },
  { id: "st-fire", name: "火焰", category: "氣氛" },
  { id: "st-sparkle", name: "閃亮", category: "氣氛" },
];

/** Transition between two adjacent video segments. */
export const TRANSITIONS = ["硬切", "淡入淡出", "白閃", "推移", "縮放"];

export const findFx = (id: string) => FX_ASSETS.find((a) => a.id === id);
export const findFilter = (id: string) => FILTER_ASSETS.find((a) => a.id === id);
export const findSticker = (id: string) => STICKER_ASSETS.find((a) => a.id === id);
