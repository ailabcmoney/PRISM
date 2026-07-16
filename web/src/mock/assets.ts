import type { FilterAsset, StickerAsset, TextTemplate, VfxAsset } from "../types";

// TODO(api): replace with GET /catalog (dcut) — effects/filters; thumbnails are not in the contract yet

/** Per-family renderable style, mirrored from backend/catalog/templates.py FAMILY_STYLE (real
 * fx CSS colors). This mock catalog is dead code with no importers outside mock/ today, but is
 * kept in sync with the contract so it still type-checks and stays truthful if ever wired up. */
const FAMILY_STYLE: Record<string, Pick<TextTemplate, "fontColor" | "strokeColor" | "strokeWidth" | "shadowColor">> = {
  baofxiao: { fontColor: "#ffd400", strokeColor: "#111111", strokeWidth: 6, shadowColor: "#ff3b30" },
  baochong: { fontColor: "#ffd23f", strokeColor: "#1a0d00", strokeWidth: 6, shadowColor: "#ff2d1a" },
  biaoti: { fontColor: "#3fe6ff", strokeColor: "#0c0a20", strokeWidth: 5, shadowColor: "#ff3d8b" },
  chaofeng: { fontColor: "#ffe14d", strokeColor: "#2b2620", strokeWidth: 3, shadowColor: null },
  ganga: { fontColor: "#c7ced6", strokeColor: "#232a33", strokeWidth: 3, shadowColor: null },
  jingxia: { fontColor: "#ff2318", strokeColor: "#0a0a0a", strokeWidth: 6, shadowColor: null },
  jinju: { fontColor: "#ffc83d", strokeColor: "#0a0a0a", strokeWidth: 2, shadowColor: null },
  ktv: { fontColor: "#00e0ff", strokeColor: "#071426", strokeWidth: 6, shadowColor: null },
  retie: { fontColor: "#ffffff", strokeColor: "#140a04", strokeWidth: 6, shadowColor: "#ff2d0f" },
  xuannian: { fontColor: "#ffcf3f", strokeColor: "#06090f", strokeWidth: 6, shadowColor: null },
};

/** Fancy-word templates. Was dcut's "特效字" catalog — now a text style, not a track item. */
export const TEXT_TEMPLATES: TextTemplate[] = [
  { id: "baofxiao-01-slam", name: "爆笑大字報·砸落", family: "baofxiao", colorTag: "暖色", ...FAMILY_STYLE.baofxiao },
  { id: "baofxiao-02-bounce", name: "爆笑大字報·彈跳", family: "baofxiao", colorTag: "暖色", ...FAMILY_STYLE.baofxiao },
  { id: "baochong-01-count", name: "暴衝計數·連擊數字", family: "baochong", colorTag: "螢光", ...FAMILY_STYLE.baochong },
  { id: "baochong-03-rocket", name: "暴衝計數·火箭噴發", family: "baochong", colorTag: "螢光", ...FAMILY_STYLE.baochong },
  { id: "jingxia-01-zoom", name: "驚嚇衝擊·爆縮", family: "jingxia", colorTag: "冷色", ...FAMILY_STYLE.jingxia },
  { id: "jingxia-05-glitch", name: "驚嚇衝擊·雜訊", family: "jingxia", colorTag: "冷色", ...FAMILY_STYLE.jingxia },
  { id: "jinju-02-fadeout", name: "金句抽暗·壓暗", family: "jinju", colorTag: "黑白", ...FAMILY_STYLE.jinju },
  { id: "jinju-06-typewriter", name: "金句抽暗·打字機", family: "jinju", colorTag: "黑白", ...FAMILY_STYLE.jinju },
  { id: "chaofeng-03-strike", name: "嘲諷吐槽·刪除線", family: "chaofeng", colorTag: "黑白", ...FAMILY_STYLE.chaofeng },
  { id: "chaofeng-08-stamp", name: "嘲諷吐槽·蓋章", family: "chaofeng", colorTag: "暖色", ...FAMILY_STYLE.chaofeng },
  { id: "ktv-01-wipe", name: "KTV逐字·掃色", family: "ktv", colorTag: "螢光", ...FAMILY_STYLE.ktv },
  { id: "ktv-06-ktvball", name: "KTV逐字·卡拉球跳", family: "ktv", colorTag: "螢光", ...FAMILY_STYLE.ktv },
  { id: "retie-02-flame", name: "熱血賽事·火焰", family: "retie", colorTag: "暖色", ...FAMILY_STYLE.retie },
  { id: "retie-05-speedline", name: "熱血賽事·速度線", family: "retie", colorTag: "冷色", ...FAMILY_STYLE.retie },
  { id: "biaoti-01-slide", name: "開場標題·滑入", family: "biaoti", colorTag: "冷色", ...FAMILY_STYLE.biaoti },
  { id: "biaoti-04-split", name: "開場標題·分割", family: "biaoti", colorTag: "黑白", ...FAMILY_STYLE.biaoti },
  { id: "ganga-02-crow", name: "尷尬冷場·烏鴉飛過", family: "ganga", colorTag: "黑白", ...FAMILY_STYLE.ganga },
  { id: "xuannian-03-countdown", name: "懸念倒數·倒數", family: "xuannian", colorTag: "冷色", ...FAMILY_STYLE.xuannian },
];

export const TEMPLATE_COLOR_TAGS = ["全部", "暖色", "冷色", "螢光", "黑白"];

// TODO(api): no screen-effect catalog exists in dcut or ailab — backend contract needed
export const VFX_ASSETS: VfxAsset[] = [
  { id: "vfx-shake", name: "震屏", category: "節奏" },
  { id: "vfx-zoompunch", name: "推鏡衝擊", category: "節奏" },
  { id: "vfx-speedline", name: "速度線", category: "節奏" },
  { id: "vfx-flash", name: "閃光", category: "光效" },
  { id: "vfx-lightleak", name: "漏光", category: "光效" },
  { id: "vfx-bloom", name: "光暈", category: "光效" },
  { id: "vfx-glitch", name: "故障雜訊", category: "數位" },
  { id: "vfx-scanline", name: "掃描線", category: "數位" },
  { id: "vfx-pixelate", name: "馬賽克", category: "數位" },
  { id: "vfx-particle", name: "粒子", category: "粒子" },
  { id: "vfx-confetti", name: "彩帶", category: "粒子" },
  { id: "vfx-sparkle", name: "閃亮碎片", category: "粒子" },
];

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

export const findTemplate = (id: string) => TEXT_TEMPLATES.find((t) => t.id === id);
export const findVfx = (id: string) => VFX_ASSETS.find((v) => v.id === id);
export const findFilter = (id: string) => FILTER_ASSETS.find((a) => a.id === id);
export const findSticker = (id: string) => STICKER_ASSETS.find((a) => a.id === id);
