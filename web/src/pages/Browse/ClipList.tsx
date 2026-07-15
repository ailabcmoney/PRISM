import { useState } from "react";
import type { Clip } from "../../types";
import { VideoPoster } from "../../components/VideoPoster";
import { sourceUrl } from "../../lib/api";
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

  return (
    <div className={styles.grid}>
      {clips.map((c) => {
        const total = c.segments.reduce((a, s) => a + (s.srcEnd - s.srcStart), 0);
        const topSeg = c.segments.reduce((best, s) => (s.score > best.score ? s : best), c.segments[0]);
        const topScore = topSeg.score;
        // Poster = the peak highlight moment (mid-point of the top-scoring segment) on the
        // source recording, cropped to 9:16 — a real frame from the cut, not a blank tile.
        const posterAt = (topSeg.srcStart + topSeg.srcEnd) / 2;
        const tags = c.tags ?? [];
        const reason = c.reason ?? "";
        const isOpen = expanded.has(c.id);
        const longReason = reason.length > REASON_LIMIT;
        const shownReason = isOpen || !longReason ? reason : reason.slice(0, REASON_LIMIT) + "…";
        return (
          <div key={c.id} className={styles.card}>
            <button type="button" className={styles.preview} onClick={() => setActive(c)}>
              <VideoPoster src={sourceUrl(c.sessionId)} at={posterAt} ratio="9/16" />
              {/* TODO(api): download the rendered clip once the file URL is available */}
              <span className={styles.download} role="button" title="下載" onClick={(e) => e.stopPropagation()}>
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
