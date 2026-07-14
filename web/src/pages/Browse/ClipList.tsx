import { useNavigate } from "react-router-dom";
import type { Clip } from "../../types";
import { VideoPlaceholder } from "../../components/VideoPlaceholder";
import { fmtClock } from "../../lib/format";
import styles from "./ClipList.module.css";

type Props = { clips: Clip[] };

export function ClipList({ clips }: Props) {
  const navigate = useNavigate();

  return (
    <div className={styles.grid}>
      {clips.map((c) => {
        const total = c.segments.reduce((a, s) => a + (s.srcEnd - s.srcStart), 0);
        const topScore = Math.max(...c.segments.map((s) => s.score));
        return (
          <button
            key={c.id}
            type="button"
            className={styles.card}
            onClick={() => navigate(`/editor/${c.sessionId}/${c.id}`)}
          >
            <VideoPlaceholder ratio="9/16" />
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
            </div>
          </button>
        );
      })}
    </div>
  );
}
