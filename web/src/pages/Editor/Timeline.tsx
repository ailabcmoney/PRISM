import type { Segment } from "../../types";
import { fmtClock } from "../../lib/format";
import styles from "./Timeline.module.css";

type Props = {
  segs: Segment[];
  selId: string;
  playhead: number;
  total: number;
  onSelectSeg: (id: string) => void;
};

/** Signal bars are scaled against this reference score, same as the handoff. */
const MAX_SCORE = 560;

export function Timeline({ segs, selId, playhead, total, onSelectSeg }: Props) {
  // Cumulative layout: each segment gets left% / width% of the finished cut.
  let acc = 0;
  const laid = segs.map((s) => {
    const left = (acc / total) * 100;
    const width = (s.dur / total) * 100;
    acc += s.dur;
    return { seg: s, left, width };
  });

  const ticks: { label: string; at: number }[] = [{ label: "0:00", at: 0 }];
  let cum = 0;
  for (const s of segs) {
    cum += s.dur;
    ticks.push({ label: fmtClock(cum), at: cum });
  }

  const phPct = Math.min(100, (playhead / total) * 100);

  return (
    <>
      <div className={styles.toolbar}>
        <span className={styles.toolTitle}>時間軸</span>
        <span className={styles.toolInfo}>
          已組 {segs.length} 段 · 成品 <span className={styles.toolNum}>{fmtClock(total)}</span>
        </span>
        <div className={styles.legend}>
          <span className={styles.legendDot} />播放頭
          <span style={{ marginLeft: 8 }}>▮ 訊號強度（越高＝越有梗）</span>
        </div>
      </div>

      <div className={styles.body}>
        <div className={styles.ruler}>
          {ticks.map((t, i) => (
            <div
              key={`${t.label}-${i}`}
              className={styles.tick}
              style={{
                left: `${Math.min(100, (t.at / total) * 100)}%`,
                transform: `translateX(${t.at === 0 ? "0" : t.at >= total ? "-100%" : "-50%"})`,
              }}
            >
              {t.label}
            </div>
          ))}
        </div>

        <div className={styles.track}>
          {laid.map(({ seg, left, width }) => (
            <button
              key={seg.id}
              type="button"
              className={`${styles.clip} ${seg.id === selId ? styles.on : ""}`}
              style={{ left: `${left}%`, width: `calc(${width}% - 5px)` }}
              onClick={() => onSelectSeg(seg.id)}
            >
              <div className={styles.clipTag}>{seg.tag}</div>
              <div className={styles.clipFoot}>
                <span className={styles.clipPunch}>{seg.punch}</span>
                <span className={styles.clipDur}>{seg.dur.toFixed(1)}s</span>
              </div>
            </button>
          ))}
          <div className={styles.playhead} style={{ left: `${phPct}%` }}>
            <div className={styles.knob} />
          </div>
        </div>

        <div className={styles.signals}>
          {laid.map(({ seg, left, width }) => (
            <div
              key={seg.id}
              className={styles.signalWrap}
              style={{ left: `${left}%`, width: `calc(${width}% - 5px)` }}
            >
              <div
                className={styles.signalBar}
                style={{ height: `${Math.min(100, Math.round((seg.score / MAX_SCORE) * 100))}%` }}
              />
              <div className={styles.signalLabel}>{seg.signalLabel}</div>
            </div>
          ))}
        </div>
      </div>
    </>
  );
}
