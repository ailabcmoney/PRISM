import { useCallback, useEffect, useRef, useState } from "react";
import { generateClipCopy, getClipCopy, saveClipCopy } from "../lib/api";

const SAVE_DEBOUNCE_MS = 800;

export type CopyPhase = "loading" | "generating" | "ready" | "error";

/** Export 頁 AI 文案：進頁讀存檔（無則自動生成）、手改 debounce 存檔、重新生成覆寫。
 * regenerate 前會取消 pending 的手改存檔，避免舊值蓋掉新生成的文案。 */
export function useClipCopy(clipId: string, platforms: string[]) {
  const [copy, setCopyState] = useState("");
  const [phase, setPhase] = useState<CopyPhase>("loading");
  const [saveFailed, setSaveFailed] = useState(false);
  const alive = useRef(true);
  const saveTimer = useRef<number | undefined>(undefined);
  const platformsRef = useRef(platforms); // regenerate 永遠帶「當下」勾選，不重建 callback
  platformsRef.current = platforms;

  useEffect(
    () => () => {
      alive.current = false;
      window.clearTimeout(saveTimer.current);
    },
    [],
  );

  const regenerate = useCallback(async () => {
    window.clearTimeout(saveTimer.current);
    setPhase("generating");
    try {
      const { copy: text } = await generateClipCopy(clipId, platformsRef.current);
      if (!alive.current) return;
      setCopyState(text);
      setSaveFailed(false);
      setPhase("ready");
    } catch {
      if (alive.current) setPhase("error");
    }
  }, [clipId]);

  useEffect(() => {
    let cancelled = false;
    setPhase("loading");
    getClipCopy(clipId)
      .then(({ copy: saved }) => {
        if (cancelled || !alive.current) return;
        if (saved !== null) {
          setCopyState(saved);
          setPhase("ready");
        } else {
          void regenerate(); // 首次進頁：沒存檔就直接真生成（沒有寫死的示意文案）
        }
      })
      .catch(() => {
        if (!cancelled && alive.current) setPhase("error");
      });
    return () => {
      cancelled = true;
    };
  }, [clipId, regenerate]);

  const setCopy = useCallback(
    (text: string) => {
      setCopyState(text);
      window.clearTimeout(saveTimer.current);
      saveTimer.current = window.setTimeout(() => {
        saveClipCopy(clipId, text)
          .then(() => alive.current && setSaveFailed(false))
          .catch(() => alive.current && setSaveFailed(true)); // 存檔失敗不擋輸入
      }, SAVE_DEBOUNCE_MS);
    },
    [clipId],
  );

  return { copy, setCopy, regenerate, phase, saveFailed };
}
