import { useEffect } from "react";
import { createPortal } from "react-dom";
import type { Clip } from "../../types";
import { PreviewStage } from "./PreviewStage";
import styles from "./PreviewModal.module.css";

type Props = {
  clip: Clip;
  playhead: number;
  /** render 成品的 URL；給了就播成品（有聲音/轉場），否則退回唯讀 canvas 合成。 */
  videoSrc?: string | null;
  onClose: () => void;
};

/** Fullscreen, read-only preview. Rendered into document.body via a portal so it escapes the
 * editor's stacking/overflow contexts (otherwise it gets clipped by a parent). */
export function PreviewModal({ clip, playhead, videoSrc, onClose }: Props) {
  useEffect(() => {
    function onKeyDown(ev: KeyboardEvent) {
      if (ev.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  return createPortal(
    <div className={styles.overlay} onClick={onClose}>
      <button type="button" className={styles.close} title="關閉" onClick={onClose}>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden>
          <path d="M6 6l12 12M18 6L6 18" />
        </svg>
      </button>
      {/* Stop propagation so clicking inside the stage doesn't fall through to the overlay's close handler. */}
      <div className={styles.stageWrap} onClick={(ev) => ev.stopPropagation()}>
        {videoSrc ? (
          <video className={styles.stage} src={videoSrc} controls autoPlay />
        ) : (
          <PreviewStage clip={clip} playhead={playhead} className={styles.stage} />
        )}
      </div>
    </div>,
    document.body,
  );
}
