import { useState, type MouseEvent } from "react";
import type { Clip } from "../../types";
import { Poster } from "../../components/Poster";
import { clipPosterUrl, videoUrl } from "../../lib/api";
import { fmtClock } from "../../lib/format";
import { ClipActionModal } from "./ClipActionModal";
import styles from "./ClipList.module.css";

type Props = { clips: Clip[] };

const REASON_LIMIT = 100;

export function ClipList({ clips }: Props) {
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [active, setActive] = useState<Clip | null>(null);

  const toggle = (id: string) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });

  const download = async (e: MouseEvent, clip: Clip) => {
    e.stopPropagation(); // 別觸發卡片的 modal
    // 先同源探一下：404（尚未 render）就別導去 JSON 錯誤頁。用 GET 而非 HEAD（FastAPI 對
    // HEAD 回 405）；正式機成功路徑是 307 → S3，redirect:"manual" 下是 opaqueredirect(status 0)
    // 且不跟轉、不抓內容，放行。本機 dev 的 200 則立刻 cancel body，不真的下載。
    const res = await fetch(videoUrl(clip.id), { redirect: "manual" });
    res.body?.cancel();
    if (res.status >= 400) {
      window.alert("這支還沒有 render 成品，先進編輯器 render 後再下載。");
      return;
    }
    const a = document.createElement("a");
    a.href = videoUrl(clip.id);
    a.download = `${clip.title}.mp4`;
    document.body.appendChild(a);
    a.click();
    a.remove();
  };

  return (
    <div className={styles.grid}>
      {clips.map((c) => {
        const total = c.segments.reduce((a, s) => a + (s.srcEnd - s.srcStart), 0);
        const topScore = Math.max(...c.segments.map((s) => s.score));
        const tags = c.tags ?? [];
        const reason = c.reason ?? "";
        const isOpen = expanded.has(c.id);
        const longReason = reason.length > REASON_LIMIT;
        const shownReason = isOpen || !longReason ? reason : reason.slice(0, REASON_LIMIT) + "…";
        return (
          <div key={c.id} className={styles.card}>
            <button type="button" className={styles.preview} onClick={() => setActive(c)}>
              <Poster src={clipPosterUrl(c.id)} ratio="9/16" />
              <span className={styles.download} role="button" title="下載" onClick={(e) => download(e, c)}>
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                  <path d="M12 3v12m0 0l-4-4m4 4l4-4M5 21h14" />
                </svg>
              </span>
            </button>
            <div className={styles.body}>
              <div className={styles.title}>{c.title}</div>
              <div className={styles.chips}>
                <span className={styles.chip}>⏱ {fmtClock(total)}</span>
                <span className={styles.chip}>✂ {c.segments.length} 段</span>
                <span className={`${styles.chip} ${styles.chipScore}`}>
                  <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                    <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" />
                  </svg>
                  {topScore}
                </span>
              </div>
              {/* TODO(api): tags come from the clip API */}
              {tags.length > 0 && (
                <div className={styles.tags}>
                  {tags.map((t) => <span key={t} className={styles.tag}>{t}</span>)}
                </div>
              )}
              {/* TODO(api): reason comes from the clip API */}
              {reason && (
                <div className={styles.reason}>
                  <span className={styles.reasonLabel}>選擇原因</span>
                  <p className={styles.reasonText}>{shownReason}</p>
                  {longReason && (
                    <button type="button" className={styles.reasonToggle} onClick={() => toggle(c.id)}>
                      {isOpen ? "隱藏" : "查看全部"}
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>
        );
      })}
      {active && <ClipActionModal clip={active} onClose={() => setActive(null)} />}
    </div>
  );
}
