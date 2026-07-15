import { useCallback, useRef, useState } from "react";
import { getJSON, postJSON, videoUrl } from "../../../lib/api";

export type PreviewPhase = "idle" | "preparing" | "error";
const POLL_MS = 1500;
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** 存檔→render→poll。沒改動時後端以內容雜湊去重，整鏈 1~3 秒；改過才真跑 ffmpeg。 */
export function usePreviewRender(saveClip: () => Promise<boolean>) {
  const [phase, setPhase] = useState<PreviewPhase>("idle");
  const busy = useRef(false);

  const ensure = useCallback(
    async (clipId: string): Promise<string | null> => {
      if (busy.current) return null;
      busy.current = true;
      setPhase("preparing");
      try {
        if (!(await saveClip())) throw new Error("save failed");
        const { jobId } = await postJSON<{ jobId: string }>(`/api/clips/${clipId}/render`);
        for (;;) {
          const job = await getJSON<{ status: string }>(`/api/jobs/${jobId}`);
          if (job.status === "done") break;
          if (job.status === "error") throw new Error("render failed");
          await sleep(POLL_MS);
        }
        setPhase("idle");
        // ?v= 只防 /api 這一跳被瀏覽器 heuristic 快取；真正的快取鍵是 307 後的 /renders/{hash} 路徑
        return `${videoUrl(clipId)}?v=${Date.now()}`;
      } catch (e) {
        console.error(e);
        setPhase("error");
        return null;
      } finally {
        busy.current = false;
      }
    },
    [saveClip],
  );

  return { ensure, phase };
}
