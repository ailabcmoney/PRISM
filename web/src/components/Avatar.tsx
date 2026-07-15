import { useState } from "react";
import styles from "./Avatar.module.css";

type Props = { size?: number; src?: string };

/** 主播頭貼：有 src 且載入成功就顯示圖，否則(沒 src / 尚未上傳 404 / 載入失敗)退回灰色人形 glyph。 */
export function Avatar({ size = 40, src }: Props) {
  const [ok, setOk] = useState(false);
  return (
    <div className={styles.avatar} style={{ width: size, height: size }}>
      {src && (
        <img
          className={`${styles.img} ${ok ? styles.ready : ""}`}
          src={src}
          alt=""
          onLoad={() => setOk(true)}
          onError={() => setOk(false)}
        />
      )}
      {!ok && (
        <svg width={size * 0.55} height={size * 0.55} viewBox="0 0 24 24" fill="currentColor" aria-hidden>
          <circle cx="12" cy="8" r="4" />
          <path d="M4 20c0-4 3.6-6 8-6s8 2 8 6v1H4z" />
        </svg>
      )}
    </div>
  );
}
