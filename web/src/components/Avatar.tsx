import styles from "./Avatar.module.css";

type Props = { size?: number };

/** Default grayscale avatar. No image asset — a person glyph on a flat tile. */
export function Avatar({ size = 40 }: Props) {
  return (
    <div className={styles.avatar} style={{ width: size, height: size }}>
      <svg width={size * 0.55} height={size * 0.55} viewBox="0 0 24 24" fill="currentColor" aria-hidden>
        <circle cx="12" cy="8" r="4" />
        <path d="M4 20c0-4 3.6-6 8-6s8 2 8 6v1H4z" />
      </svg>
    </div>
  );
}
