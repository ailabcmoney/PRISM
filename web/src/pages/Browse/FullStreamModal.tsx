import { useEffect } from "react";
import { createPortal } from "react-dom";
import type { Session } from "../../types";
import { sourceUrl } from "../../lib/api";
import styles from "./FullStreamModal.module.css";

type Props = { session: Session; onClose: () => void };

export function FullStreamModal({ session, onClose }: Props) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return createPortal(
    <div className={styles.overlay} onClick={onClose}>
      <button type="button" className={styles.close} onClick={onClose}>✕</button>
      <div className={styles.body} onClick={(e) => e.stopPropagation()}>
        <div className={styles.title}>{session.title}</div>
        {/* Real source stream is already served by the backend. */}
        <video className={styles.video} src={sourceUrl(session.id)} controls preload="metadata" />
      </div>
    </div>,
    document.body,
  );
}
