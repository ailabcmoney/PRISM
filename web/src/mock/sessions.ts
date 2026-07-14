import type { Session } from "../types";
import { MOCK_STREAMERS } from "./streamers";

// TODO(api): replace with GET /api/streamers/{id}/packages — mock data until the contract lands

type Seed = Omit<Session, "id" | "streamerId">;

const SEEDS: Seed[][] = [
  [
    { title: "週五深夜雜談・抽獎場", durationSec: 5832, commentCount: 12480, giftCount: 3205, highlightCount: 18 },
    { title: "生日場・粉絲點歌大會", durationSec: 7210, commentCount: 20140, giftCount: 8890, highlightCount: 26 },
    { title: "睡前雜談・小夜燈", durationSec: 3120, commentCount: 4260, giftCount: 780, highlightCount: 7 },
  ],
  [
    { title: "開台三週年・回顧特別場", durationSec: 6640, commentCount: 15320, giftCount: 5410, highlightCount: 21 },
    { title: "遊戲亂鬥・觀眾同樂", durationSec: 4980, commentCount: 9870, giftCount: 1620, highlightCount: 12 },
  ],
  [
    { title: "深夜點唱機・整場清唱", durationSec: 5400, commentCount: 11020, giftCount: 4300, highlightCount: 19 },
    { title: "翻唱練習・跟著唱", durationSec: 2760, commentCount: 3380, giftCount: 520, highlightCount: 6 },
  ],
  [
    { title: "新人第一次開台", durationSec: 2400, commentCount: 1820, giftCount: 240, highlightCount: 4 },
    { title: "午後閒聊・追劇雜談", durationSec: 3960, commentCount: 3640, giftCount: 610, highlightCount: 8 },
  ],
  [
    { title: "極限挑戰・一命通關", durationSec: 8100, commentCount: 17650, giftCount: 2980, highlightCount: 23 },
    { title: "雙人連線・翻車現場", durationSec: 5220, commentCount: 8410, giftCount: 1340, highlightCount: 11 },
  ],
  [
    { title: "隨機聊天・什麼都聊", durationSec: 3300, commentCount: 2470, giftCount: 350, highlightCount: 5 },
    { title: "深夜哲學・人生大哉問", durationSec: 4500, commentCount: 5130, giftCount: 900, highlightCount: 9 },
  ],
];

export const MOCK_SESSIONS: Session[] = MOCK_STREAMERS.flatMap((s, si) =>
  SEEDS[si].map((seed, i) => ({ ...seed, id: `s${si + 1}-${i + 1}`, streamerId: s.id })),
);

export const sessionsOf = (streamerId: string) =>
  MOCK_SESSIONS.filter((s) => s.streamerId === streamerId);

export const findSession = (id: string) => MOCK_SESSIONS.find((s) => s.id === id);
