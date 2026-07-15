import styles from "./TopBar.module.css";

type Props = {
  clipTitle: string;
  onExport: () => void;
  exportLabel: string;
  exporting: boolean;
};

export function TopBar({ clipTitle, onExport, exportLabel, exporting }: Props) {
  return (
    <header className={styles.bar}>
      <div className={styles.title}>編輯影片 · {clipTitle}</div>
      <div className={styles.actions}>
        <button type="button" className={styles.primary} onClick={onExport} disabled={exporting}>
          {exportLabel}
        </button>
      </div>
    </header>
  );
}
