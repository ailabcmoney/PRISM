import styles from "./AssetThumb.module.css";

// TODO(api): asset thumbnails are not in the catalog contract yet
type Props = {
  label: string;
  selected?: boolean;
};

/** Grayscale striped placeholder tile for a media asset. No image asset — an abstract glyph
 * (drawn with SVG, not an emoji) stands in for the thumbnail until the catalog contract ships one. */
export function AssetThumb({ label, selected = false }: Props) {
  return (
    <div className={styles.root}>
      <div className={`${styles.tile} ${selected ? styles.selected : ""}`}>
        <svg className={styles.glyph} width="28" height="28" viewBox="0 0 24 24" fill="none" aria-hidden>
          <rect x="3" y="3" width="12" height="12" rx="2.5" stroke="currentColor" strokeWidth="1.6" />
          <circle cx="17.5" cy="17.5" r="4.5" stroke="currentColor" strokeWidth="1.6" />
        </svg>
      </div>
      <div className={styles.label}>{label}</div>
    </div>
  );
}
