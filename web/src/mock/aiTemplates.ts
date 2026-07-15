// TODO(api): replace with GET /api/ai-templates — editing-style templates; mock until the contract lands
export type AiTemplate = { id: string; name: string; desc: string };

export const AI_TEMPLATES: AiTemplate[] = [
  { id: "fast", name: "快節奏", desc: "短切快剪、重拍點" },
  { id: "emotional", name: "抒情慢剪", desc: "長鏡、留白、情緒堆疊" },
  { id: "meme", name: "迷因梗", desc: "誇張花字、梗點放大" },
  { id: "unbox", name: "開箱介紹", desc: "重點條列、資訊字卡" },
  { id: "hype", name: "熱血高能", desc: "強節奏、特效衝擊" },
  { id: "clean", name: "簡約乾淨", desc: "極簡字幕、少特效" },
];
