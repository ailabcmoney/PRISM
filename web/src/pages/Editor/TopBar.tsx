import { useNavigate } from "react-router-dom";
import styles from "./TopBar.module.css";

type Props = {
  clipTitle: string;
  sessionId: string;
  clipId: string;
};

export function TopBar({ clipTitle, sessionId, clipId }: Props) {
  const navigate = useNavigate();
  return (
    <header className={styles.bar}>
      <button type="button" className={styles.back} title="返回" onClick={() => navigate(-1)}>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M15 18l-6-6 6-6" />
        </svg>
      </button>
      <div className={styles.title}>編輯影片 · {clipTitle}</div>
      <div className={styles.actions}>
        <button type="button" className={styles.primary} onClick={() => navigate(`/export/${sessionId}/${clipId}`)}>
          完成 · 輸出 9:16 ›
        </button>
      </div>
    </header>
  );
}
