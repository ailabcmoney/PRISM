import { useState } from "react";
import type { Clip, Selection } from "../../types";
import type { EditorAction } from "./state/editorReducer";
import { fmtClock } from "../../lib/format";
import { PreviewStage } from "./PreviewStage";
import { PreviewModal } from "./PreviewModal";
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
};

/** Interactive 9:16 stage + transport controls, with an expand button that opens a read-only
 * fullscreen preview (<PreviewModal>) sharing the same <PreviewStage>. */
export function Preview({ clip, total, playhead, playing, onTogglePlay, selection, onSelect, dispatch }: Props) {
  const [expanded, setExpanded] = useState(false);

  return (
    <>
      <PreviewStage
        clip={clip}
        playhead={playhead}
        interactive
        selection={selection}
        onSelect={onSelect}
        dispatch={dispatch}
        onExpand={() => setExpanded(true)}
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
      </div>

      {expanded && <PreviewModal clip={clip} playhead={playhead} onClose={() => setExpanded(false)} />}
    </>
  );
}
