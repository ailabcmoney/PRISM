import type { Segment } from "../../types";
import { FILTER_CSS, FILTER_TINT } from "../../mock";
import { VideoPlaceholder } from "../../components/VideoPlaceholder";
import { fmtClock } from "../../lib/format";
import styles from "./Preview.module.css";

type Props = {
  seg: Segment;
  segIndex: number;
  segCount: number;
  total: number;
  playhead: number;
  playing: boolean;
  onTogglePlay: () => void;
};

/** Preview scale factor for the fx-text offset sliders, same as the handoff. */
const FX_SCALE = 0.16;

export function Preview({ seg, segIndex, segCount, total, playhead, playing, onTogglePlay }: Props) {
  const chat = [
    { user: seg.trigUser, text: seg.trigText },
    { user: "觀眾123", text: "這段一定要剪出來" },
    { user: "路人甲", text: "哈哈哈哈笑死" },
  ];

  return (
    <>
      <div className={styles.frame}>
        {/* Base layer: filter/tint apply only to the striped surface, never to the overlay text
            below — CSS `filter` creates a new containing block that would otherwise reach into
            children and color-shift the subtitles/chat (e.g. invert the whole overlay). */}
        <VideoPlaceholder
          ratio="fill"
          showPlay={false}
          filter={FILTER_CSS[seg.filter]}
          tint={FILTER_TINT[seg.filter]}
          className={styles.base}
        />

        <div className={styles.overlays}>
          <div className={styles.vignette} />

          <div className={styles.badge}>
            <span className={styles.dot} />
            LIVE 回放
          </div>
          <div className={styles.filterName}>{seg.filter}</div>

          <div className={styles.chat}>
            {chat.map((c, i) => (
              <div
                key={`${c.user}-${i}`}
                className={styles.bubble}
                style={{ animation: `floatUp .4s ${i * 0.08}s both` }}
              >
                <b className={styles.bubbleUser}>{c.user}</b> {c.text}
              </div>
            ))}
          </div>

          <div className={styles.punchWrap}>
            <div
              className={styles.punch}
              style={{
                transform: `translate(${seg.dx * FX_SCALE}px, ${seg.dy * FX_SCALE}px) scale(${seg.scale / 100}) rotate(-3deg)`,
              }}
            >
              {seg.punch}
            </div>
          </div>

          <div className={styles.subtitle}>
            <div className={styles.subtitleText}>{seg.subtitle}</div>
          </div>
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
          <div className={styles.scrubFill} style={{ width: `${Math.min(100, (playhead / total) * 100)}%` }} />
        </div>
        <div className={styles.segLabel}>段 {segIndex + 1}／{segCount} · {seg.tag}</div>
      </div>
    </>
  );
}
