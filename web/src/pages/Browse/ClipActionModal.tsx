import { useEffect } from "react";
import { createPortal } from "react-dom";
import { useNavigate } from "react-router-dom";
import type { Clip } from "../../types";
import { videoUrl } from "../../lib/api";
import styles from "./ClipActionModal.module.css";

type Props = { clip: Clip; onClose: () => void };

export function ClipActionModal({ clip, onClose }: Props) {
  const navigate = useNavigate();
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const go = (path: string) => { onClose(); navigate(path); };

  return createPortal(
    <div className={styles.overlay} onClick={onClose}>
      <div className={styles.body} onClick={(e) => e.stopPropagation()}>
        <div className={styles.previewCol}>
          {/* Rendered clip preview (real backend video). */}
          <video className={styles.video} src={videoUrl(clip.id)} controls preload="metadata" />
        </div>
        <div className={styles.actionCol}>
          <div className={styles.clipTitle}>{clip.title}</div>
          <button type="button" className={styles.primary} onClick={() => go(`/export/${clip.sessionId}/${clip.id}`)}>發布</button>
          <button type="button" className={styles.action} onClick={() => go(`/simple-editor/${clip.sessionId}/${clip.id}`)}>簡易編輯</button>
          <button type="button" className={styles.action} onClick={() => go(`/editor/${clip.sessionId}/${clip.id}`)}>專業編輯</button>
          <button type="button" className={styles.close} onClick={onClose}>關閉</button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
