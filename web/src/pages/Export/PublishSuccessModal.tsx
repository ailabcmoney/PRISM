import { createPortal } from "react-dom";
import type { ReactNode } from "react";
import styles from "./PublishSuccessModal.module.css";

type Platform = { id: string; label: string; icon: ReactNode };

type Props = {
  platforms: Platform[]; // the selected platforms
  onClose: () => void;
};

/** Mock "published" confirmation: shows which platforms it went to plus a placeholder
 * "view post" action. No backend publish exists — this is a demo flow. */
export function PublishSuccessModal({ platforms, onClose }: Props) {
  return createPortal(
    <div className={styles.overlay} onClick={onClose}>
      <div className={styles.card} onClick={(e) => e.stopPropagation()}>
        <div className={styles.check} aria-hidden>
          <svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M20 6L9 17l-5-5" />
          </svg>
        </div>
        <div className={styles.title}>發布成功</div>
        <div className={styles.subtitle}>已發布到</div>
        <div className={styles.platforms}>
          {platforms.map((p) => (
            <span key={p.id} className={styles.platformIcon} title={p.label}>{p.icon}</span>
          ))}
        </div>
        <a className={styles.viewBtn} href="#" onClick={(e) => e.preventDefault()}>查看文章</a>
        <button type="button" className={styles.closeBtn} onClick={onClose}>關閉</button>
      </div>
    </div>,
    document.body,
  );
}
