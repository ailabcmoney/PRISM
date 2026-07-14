import type { Clip } from "../../types";
import { activeFilter } from "./state/derive";
import { findFilter } from "../../mock";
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

/**
 * Minimal preview for the new track model: filter compositing only. Text,
 * sticker and vfx overlay rendering is rebuilt on top of this in Task 9.
 *
 * The filter is applied only to <VideoPlaceholder> (the striped surface);
 * every overlay (badge, filter name, ...) lives in the sibling `.overlays`
 * layer so CSS `filter` never reaches it — otherwise picking a filter like
 * "負片衝擊" (invert) would flip overlay text colors too.
 */
export function Preview({ clip, total, playhead, playing, onTogglePlay }: Props) {
  const filterItem = activeFilter(clip, playhead);
  const filter = filterItem ? findFilter(filterItem.filterId) : undefined;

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
          <div
            className={styles.scrubFill}
            style={{ width: `${total ? Math.min(100, (playhead / total) * 100) : 0}%` }}
          />
        </div>
      </div>
    </>
  );
}
