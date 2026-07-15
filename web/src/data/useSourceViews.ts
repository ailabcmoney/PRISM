import { useEffect, useState } from "react";
import { getJSON } from "../lib/api";

export type Sentence = { start: number; end: number; text: string };
export type CommentEvent = { t: number; type: "chat" | "gift"; user: string; text: string; value?: number };

/** 回陣列（未載入 → []），內部管理 loading，呼叫端不變。 */
function useSource<T>(path: string | null): T[] {
  const [data, setData] = useState<T[]>([]);
  useEffect(() => {
    if (path === null) {
      setData([]);
      return;
    }
    let alive = true;
    getJSON<T[]>(path)
      .then((d) => alive && setData(d))
      .catch(() => alive && setData([]));
    return () => {
      alive = false;
    };
  }, [path]);
  return data;
}

export const useTranscript = (sessionId: string | null): Sentence[] =>
  useSource<Sentence>(sessionId ? `/api/sessions/${sessionId}/transcript` : null);

export const useComments = (sessionId: string | null): CommentEvent[] =>
  useSource<CommentEvent>(sessionId ? `/api/sessions/${sessionId}/comments` : null);
