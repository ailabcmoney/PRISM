import { Link } from "react-router-dom";
import type { Clip, Session } from "../../types";
import styles from "./TopBar.module.css";

type Props = {
  session: Session;
  clips: Clip[];
  clipId: string;
  onSelectClip: (id: string) => void;
  onReroll: () => void;
};

export function TopBar({ session, clips, clipId, onSelectClip, onReroll }: Props) {
  return (
    <header className={styles.bar}>
      <Link to="/" className={styles.brand} title="回入口頁">
        <div className={styles.logo}>🎬</div>
        <div style={{ minWidth: 0 }}>
          <div className={styles.title}>高光剪輯台</div>
          <div className={styles.sub}>{session.title}</div>
        </div>
      </Link>

      <div className={styles.switcher}>
        {clips.map((c) => (
          <button
            key={c.id}
            type="button"
            className={`${styles.tab} ${c.id === clipId ? styles.on : ""}`}
            onClick={() => onSelectClip(c.id)}
          >
            <span style={{ fontSize: 14 }}>✨</span>
            <span className={styles.tabName}>{c.title}</span>
            <span className={styles.count}>{c.segments.length}</span>
          </button>
        ))}
      </div>

      <div className={styles.actions}>
        <button type="button" className={styles.ghost} onClick={onReroll} title="重新生成本備選片的特效與濾鏡">
          🎲 重骰
        </button>
        <button type="button" className={styles.primary}>完成 · 輸出 9:16 ›</button>
      </div>
    </header>
  );
}
