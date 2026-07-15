import { useState } from "react";
import styles from "./Poster.module.css";

type Props = { src: string; ratio: "16/9" | "9/16" };

/** 靜態縮圖：<img> 疊在斜紋底上 + 播放鍵。縮圖尚未產生(404)或載入失敗 → 保留斜紋，
 *  卡片永不空白。<img> click-through，卡片本身接點擊。 */
export function Poster({ src, ratio }: Props) {
  const [ok, setOk] = useState(false);
  return (
    <div className={`${styles.frame} ${ratio === "9/16" ? styles.r916 : styles.r169}`}>
      <img
        className={`${styles.img} ${ok ? styles.ready : ""}`}
        src={src}
        alt=""
        loading="lazy"
        onLoad={() => setOk(true)}
        onError={() => setOk(false)}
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
