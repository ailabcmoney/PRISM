import type { Clip, Session } from "../../types";
import { fmtClock, fmtCount } from "../../lib/format";
import styles from "./ClipBin.module.css";

type Props = {
  session: Session;
  clips: Clip[];
  clipId: string;
  onSelectClip: (id: string) => void;
};

export function ClipBin({ session, clips, clipId, onSelectClip }: Props) {
  return (
    <>
      <div className={styles.head}>備選影片 · 同素材多剪法</div>
      <div className={styles.list}>
        {clips.map((c) => {
          const dur = c.segments.reduce((a, s) => a + s.dur, 0);
          const on = c.id === clipId;
          return (
            <button
              key={c.id}
              type="button"
              className={`${styles.card} ${on ? styles.on : ""}`}
              onClick={() => onSelectClip(c.id)}
            >
              <div className={styles.row}>
                <div className={styles.dot}>✨</div>
                <div className={styles.meta}>
                  <div className={styles.name}>{c.title}</div>
                  <div className={styles.sub}>{c.segments.length} 段 · 約 {fmtClock(dur)}</div>
                </div>
                <div className={styles.check}>✓</div>
              </div>
              <div className={styles.track}>
                {/* Bar length is relative to a 6s reference cut, same as the handoff. */}
                <div className={styles.fill} style={{ width: `${Math.min(100, (dur / 6) * 100)}%` }} />
              </div>
            </button>
          );
        })}
      </div>

      <div className={styles.stats}>
        <div className={styles.statsHead}>來源直播</div>
        <div className={styles.statRow}>
          <span className={styles.statLabel}>⏱ 時長</span>
          <span className={styles.statValue}>{fmtClock(session.durationSec)}</span>
        </div>
        <div className={styles.statRow}>
          <span className={styles.statLabel}>💬 留言</span>
          <span className={styles.statValue}>{fmtCount(session.commentCount)}</span>
        </div>
        <div className={styles.statRow}>
          <span className={styles.statLabel}>💎 打賞</span>
          <span className={styles.statValue}>{fmtCount(session.giftCount)}</span>
        </div>
        <div className={styles.statRow}>
          <span className={styles.statLabel}>✨ 高光段</span>
          <span className={`${styles.statValue} ${styles.accent}`}>{session.highlightCount}</span>
        </div>
      </div>
    </>
  );
}
