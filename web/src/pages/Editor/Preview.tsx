import type { Clip } from "../../types";
import { findFilter } from "../../mock";
import { segAt } from "./state/derive";
import { VideoPlaceholder } from "../../components/VideoPlaceholder";
import { fmtClock } from "../../lib/format";
import styles from "./Preview.module.css";

type Props = {
  clip: Clip;
  total: number;
  playhead: number;
  playing: boolean;
  onTogglePlay: () => void;
};

export function Preview({ clip, total, playhead, playing, onTogglePlay }: Props) {
  const seg = segAt(clip, playhead) ?? clip.segments[0];
  const filter = findFilter(seg.filter);

  return (
    <>
      <div className={styles.frame}>
        <VideoPlaceholder
          ratio="fill"
          showPlay={false}
          className={styles.surface}
          filter={filter?.cssFilter}
          tint={filter?.tint}
        />
        <div className={styles.overlays}>
          <div className={styles.vignette} />
          <div className={styles.badge}>
            <span className={styles.dot} />
            LIVE 回放
          </div>
          <div className={styles.filterName}>{filter?.name ?? "無濾鏡"}</div>
        </div>
      </div>

      <div className={styles.transport}>
        <button type="button" className={styles.play} onClick={onTogglePlay}>
          {playing ? "⏸" : "▶"}
        </button>
        <div className={styles.time}>
          <span className={styles.cur}>{fmtClock(playhead)}</span>{" "}
          <span className={styles.tot}>/ {fmtClock(total)}</span>
        </div>
        <div className={styles.scrub}>
          <div className={styles.scrubFill} style={{ width: `${total ? Math.min(100, (playhead / total) * 100) : 0}%` }} />
        </div>
      </div>
    </>
  );
}
