// TODO(api): replace with GET /api/assets (effects / filters / stickers / bgm) — mock data until the contract lands

export const EFFECTS = [
  "爆笑大字報", "暴衝計數", "驚嚇衝擊", "金句抽暗", "嘲諷吐槽",
  "KTV逐字", "熱血賽事", "開場標題", "尷尬冷場", "懸念倒數",
];

export const FILTERS = [
  "賽博青橙", "電影暗調", "夜店霓虹", "負片衝擊", "膠片暖",
  "黑白高反差", "震屏節奏", "柔光美顏", "彩虹", "復古VHS",
];

export const FILTER_CSS: Record<string, string> = {
  賽博青橙: "saturate(1.5) contrast(1.08) hue-rotate(-8deg)",
  電影暗調: "contrast(1.15) brightness(.85) saturate(.9)",
  夜店霓虹: "saturate(1.8) contrast(1.1)",
  負片衝擊: "invert(1) hue-rotate(180deg)",
  膠片暖: "sepia(.35) saturate(1.2) brightness(1.03)",
  黑白高反差: "grayscale(1) contrast(1.28)",
  震屏節奏: "contrast(1.2) saturate(1.3)",
  柔光美顏: "brightness(1.08) saturate(1.05)",
  彩虹: "saturate(1.7) hue-rotate(18deg)",
  復古VHS: "saturate(1.2) contrast(.95) sepia(.2)",
};

export const FILTER_TINT: Record<string, string> = {
  賽博青橙: "linear-gradient(120deg,rgba(0,150,255,.30),rgba(255,130,40,.30))",
  電影暗調: "linear-gradient(0deg,rgba(20,20,55,.40),transparent)",
  夜店霓虹: "linear-gradient(120deg,rgba(255,0,170,.34),rgba(0,210,255,.30))",
  負片衝擊: "linear-gradient(0deg,rgba(120,0,120,.30),rgba(0,120,120,.22))",
  膠片暖: "linear-gradient(0deg,rgba(255,160,70,.30),transparent)",
  黑白高反差: "linear-gradient(0deg,rgba(140,140,140,.30),transparent)",
  震屏節奏: "linear-gradient(120deg,rgba(255,80,80,.24),rgba(120,120,255,.24))",
  柔光美顏: "linear-gradient(0deg,rgba(255,200,210,.26),transparent)",
  彩虹: "linear-gradient(120deg,rgba(255,80,80,.24),rgba(80,255,180,.20),rgba(120,120,255,.24))",
  復古VHS: "linear-gradient(0deg,rgba(120,90,60,.30),transparent)",
};
