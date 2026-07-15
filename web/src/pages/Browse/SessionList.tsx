import type { Session } from "../../types";
import { Poster } from "../../components/Poster";
import { posterUrl } from "../../lib/api";
import { fmtClock, fmtCount } from "../../lib/format";
import styles from "./SessionList.module.css";

type Props = { sessions: Session[]; selectedId: string | null; onSelect: (s: Session) => void };

export function SessionList({ sessions, selectedId, onSelect }: Props) {
  return (
    <div className={styles.list}>
      {sessions.map((s) => (
        <button
          key={s.id}
          type="button"
          className={`${styles.card} ${selectedId === s.id ? styles.active : ""}`}
          onClick={() => onSelect(s)}
        >
          <Poster src={posterUrl(s.id)} ratio="16/9" />
          <div className={styles.body}>
            <div className={styles.title}>{s.title}</div>
            <div className={styles.stats}>
              <span className={styles.stat}>⏱ <span className={styles.num}>{fmtClock(s.durationSec)}</span></span>
              <span className={styles.stat}>💬 <span className={styles.num}>{fmtCount(s.commentCount)}</span></span>
            </div>
          </div>
        </button>
      ))}
    </div>
  );
}
