import { useState } from "react";
import type { Clip, Selection, TrackKind } from "../../types";
import type { EditorAction } from "./state/editorReducer";
import { fmtClock } from "../../lib/format";
import { PreviewStage } from "./PreviewStage";
import { PreviewModal } from "./PreviewModal";
import type { AssetDrag } from "./timeline/TrackLane";
import styles from "./Preview.module.css";

type Props = {
  clip: Clip;
  total: number;
  playhead: number;
  playing: boolean;
  onTogglePlay: () => void;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean) => void;
  dispatch: (a: EditorAction) => void;
  addAssetItem: (
    kind: TrackKind,
    assetId: string,
    start: number,
    opts?: { text?: string; x?: number; y?: number },
  ) => void;
};

/** Interactive 9:16 stage + transport controls, with an expand button that opens a read-only
 * fullscreen preview (<PreviewModal>) sharing the same <PreviewStage>. */
export function Preview({
  clip,
  total,
  playhead,
  playing,
  onTogglePlay,
  selection,
  onSelect,
  dispatch,
  addAssetItem,
}: Props) {
  const [expanded, setExpanded] = useState(false);

  // Sticker/vfx/filter dragged straight onto the stage from the right rail: starts at the
  // current playhead; only stickers carry x/y (vfx/filter items have no position of their own).
  function handleDropAsset(payload: AssetDrag, x: number, y: number) {
    addAssetItem(payload.kind, payload.id, playhead, payload.kind === "sticker" ? { x, y } : undefined);
  }

  return (
    <>
      <PreviewStage
        clip={clip}
        playhead={playhead}
        interactive
        selection={selection}
        onSelect={onSelect}
        dispatch={dispatch}
        onDropAsset={handleDropAsset}
      />

      <div className={styles.transport}>
        <button type="button" className={styles.play} onClick={onTogglePlay}>
          {playing ? "⏸" : "▶"}
        </button>
        <div className={styles.time}>
          <span className={styles.cur}>{fmtClock(playhead)}</span>{" "}
          <span className={styles.tot}>/ {fmtClock(total)}</span>
        </div>
        <div className={styles.scrub}>
          <div
            className={styles.scrubFill}
            style={{ width: `${total ? Math.min(100, (playhead / total) * 100) : 0}%` }}
          />
        </div>
        <button type="button" className={styles.expandBtn} title="放大預覽" onClick={() => setExpanded(true)}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d="M8 3H3v5M16 3h5v5M21 16v5h-5M3 16v5h5" />
          </svg>
        </button>
      </div>

      {expanded && <PreviewModal clip={clip} playhead={playhead} onClose={() => setExpanded(false)} />}
    </>
  );
}
