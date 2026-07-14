import { useEffect } from "react";
import type { Clip } from "../../types";
import { PreviewStage } from "./PreviewStage";
import styles from "./PreviewModal.module.css";

type Props = {
  clip: Clip;
  playhead: number;
  onClose: () => void;
};

/** Fullscreen, read-only preview — the same composited stage as the inline preview, scaled up. */
export function PreviewModal({ clip, playhead, onClose }: Props) {
  useEffect(() => {
    function onKeyDown(ev: KeyboardEvent) {
      if (ev.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  return (
    <div className={styles.overlay} onClick={onClose}>
      <button type="button" className={styles.close} title="關閉" onClick={onClose}>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden>
          <path d="M6 6l12 12M18 6L6 18" />
        </svg>
      </button>
      {/* Stop propagation so clicking inside the stage doesn't fall through to the overlay's close handler. */}
      <div className={styles.stageWrap} onClick={(ev) => ev.stopPropagation()}>
        <PreviewStage clip={clip} playhead={playhead} className={styles.stage} />
      </div>
    </div>
  );
}
