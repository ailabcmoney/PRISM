import styles from "./TopBar.module.css";

type Props = {
  clipTitle: string;
};

export function TopBar({ clipTitle }: Props) {
  return (
    <header className={styles.bar}>
      <div className={styles.title}>編輯影片 · {clipTitle}</div>
      <div className={styles.actions}>
        <button type="button" className={styles.primary}>
          完成 · 輸出 9:16 ›
        </button>
      </div>
    </header>
  );
}
