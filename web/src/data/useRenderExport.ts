import { useCallback, useRef, useState } from "react";
import type { Clip } from "../types";
import { getJSON, postJSON, putJSON, videoUrl } from "../lib/api";

type Phase = "idle" | "saving" | "rendering" | "done" | "error";
export type ExportStatus = { phase: Phase; message: string };

const POLL_MS = 1500;
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export function useRenderExport() {
  const [status, setStatus] = useState<ExportStatus>({ phase: "idle", message: "" });
  const busy = useRef(false);

  const exportClip = useCallback(async (clip: Clip) => {
    if (busy.current) return;
    busy.current = true;
    try {
      setStatus({ phase: "saving", message: "儲存中…" });
      await putJSON(`/api/clips/${clip.id}`, clip);

      setStatus({ phase: "rendering", message: "輸出中…" });
      const { jobId } = await postJSON<{ jobId: string }>(`/api/clips/${clip.id}/render`);

      // 輪詢 job 直到 done / error
      for (;;) {
        await sleep(POLL_MS);
        const job = await getJSON<{ status: string }>(`/api/jobs/${jobId}`);
        if (job.status === "done") break;
        if (job.status === "error") throw new Error("render 失敗");
      }

      // 觸發瀏覽器下載
      const a = document.createElement("a");
      a.href = videoUrl(clip.id);
      a.download = `${clip.title || clip.id}.mp4`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setStatus({ phase: "done", message: "下載完成" });
    } catch (e) {
      setStatus({ phase: "error", message: "輸出失敗，請重試" });
      // eslint-disable-next-line no-console
      console.error(e);
    } finally {
      busy.current = false;
    }
  }, []);

  return { exportClip, status };
}
