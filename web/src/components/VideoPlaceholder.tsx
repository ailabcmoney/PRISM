import type { ReactNode } from "react";
import styles from "./VideoPlaceholder.module.css";

type Props = {
  ratio: "16/9" | "9/16" | "fill";
  /** CSS filter string applied to the striped surface (used by the editor's filter picker). */
  filter?: string;
  /** Full-bleed gradient overlay blended over the surface. */
  tint?: string;
  showPlay?: boolean;
  className?: string;
  children?: ReactNode;
};

const RATIO_CLASS = { "16/9": styles.r169, "9/16": styles.r916, fill: styles.fill } as const;

/** Stand-in for real footage: striped surface + play glyph. No <video>, no image asset. */
export function VideoPlaceholder({
  ratio,
  filter,
  tint,
  showPlay = true,
  className,
  children,
}: Props) {
  return (
    <div className={`${styles.ph} ${RATIO_CLASS[ratio]} ${className ?? ""}`} style={{ filter }}>
      {tint && <div className={styles.tint} style={{ background: tint }} />}
      {showPlay && (
        <div className={styles.play}>
          <div className={styles.playDisc}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden>
              <path d="M8 5v14l11-7z" />
            </svg>
          </div>
        </div>
      )}
      {children}
    </div>
  );
}
