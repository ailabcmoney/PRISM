import { useState } from "react";
import styles from "./AssetThumb.module.css";

type Props = {
  label: string;
  /** Backend-served preview image (/assets/...). Falls back to the placeholder glyph when
   * absent or when the image fails to load. */
  thumbnailUrl?: string;
  selected?: boolean;
};

/** Tile for a media asset. Shows the catalog `thumbnailUrl` when it loads; otherwise an abstract
 * SVG glyph (drawn, not an emoji) stands in over the striped placeholder background. */
export function AssetThumb({ label, thumbnailUrl, selected = false }: Props) {
  const [broken, setBroken] = useState(false);
  return (
    <div className={styles.root}>
      <div className={`${styles.tile} ${selected ? styles.selected : ""}`}>
        {thumbnailUrl && !broken ? (
          <img
            className={styles.image}
            src={thumbnailUrl}
            alt=""
            loading="lazy"
            onError={() => setBroken(true)}
          />
        ) : (
          <svg className={styles.glyph} width="28" height="28" viewBox="0 0 24 24" fill="none" aria-hidden>
            <rect x="3" y="3" width="12" height="12" rx="2.5" stroke="currentColor" strokeWidth="1.6" />
            <circle cx="17.5" cy="17.5" r="4.5" stroke="currentColor" strokeWidth="1.6" />
          </svg>
        )}
      </div>
      <div className={styles.label}>{label}</div>
    </div>
  );
}
