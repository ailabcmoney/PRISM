import { useState } from "react";
import styles from "./VideoPoster.module.css";

type Props = {
  /** Video URL to pull the poster frame from (source recording or rendered clip). */
  src: string;
  /** Seconds to seek to for the still. Clamped into [0.1, duration). */
  at: number;
  ratio: "16/9" | "9/16";
};

/**
 * A still-frame poster backed by a real <video>, not an image asset: seek to `at`,
 * reveal the frame once it lands. Striped surface + play glyph stay visible while it
 * loads and remain as the fallback if the video errors — so a card is never blank.
 * The <video> is muted, never plays, and is click-through (the card owns the click).
 */
export function VideoPoster({ src, at, ratio }: Props) {
  const [ready, setReady] = useState(false);
  return (
    <div className={`${styles.frame} ${ratio === "9/16" ? styles.r916 : styles.r169}`}>
      <video
        className={`${styles.video} ${ready ? styles.ready : ""}`}
        src={src}
        muted
        playsInline
        preload="metadata"
        tabIndex={-1}
        aria-hidden
        onLoadedMetadata={(e) => {
          const v = e.currentTarget;
          const dur = Number.isFinite(v.duration) ? v.duration : at + 1;
          v.currentTime = Math.min(Math.max(at, 0.1), Math.max(0.1, dur - 0.05));
        }}
        onSeeked={() => setReady(true)}
        onError={() => setReady(false)}
      />
      <div className={styles.play} aria-hidden>
        <div className={styles.playDisc}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor">
            <path d="M8 5v14l11-7z" />
          </svg>
        </div>
      </div>
    </div>
  );
}
