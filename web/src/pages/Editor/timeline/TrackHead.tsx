import type { Track, TrackKind } from "../../../types";
import type { EditorAction } from "../state/editorReducer";
import styles from "./TrackHead.module.css";

const KIND_ICON: Record<TrackKind, string> = { text: "🅣", sticker: "🖼", vfx: "✨", filter: "🎨" };
const KIND_LABEL: Record<TrackKind, string> = { text: "文字", sticker: "貼圖", vfx: "特效", filter: "濾鏡" };

type Props = {
  /** "video" renders the fixed video-segment row; a Track renders a generic overlay row. */
  track: Track | "video";
  height: number;
  playhead: number;
  /** Hide the delete button when this is the last track of its kind (mirrors the reducer's own guard). */
  canRemove: boolean;
  dispatch: (a: EditorAction) => void;
};

export function TrackHead({ track, height, playhead, canRemove, dispatch }: Props) {
  if (track === "video") {
    return (
      <div className={styles.row} style={{ height }}>
        <span className={styles.icon} title="影片">🎬</span>
        <button
          type="button"
          className={styles.coverBtn}
          title="以目前畫面設為封面"
          onClick={() => dispatch({ type: "setCover", at: playhead })}
        >
          設為封面
        </button>
      </div>
    );
  }

  return (
    <div className={`${styles.row} ${track.hidden ? styles.hidden : ""}`} style={{ height }}>
      <span className={styles.icon} title={KIND_LABEL[track.kind]}>
        {KIND_ICON[track.kind]}
      </span>
      <div className={styles.btns}>
        <button
          type="button"
          className={styles.btn}
          title="顯示或隱藏"
          onClick={() => dispatch({ type: "toggleTrackHidden", trackId: track.id })}
        >
          👁
        </button>
        <button
          type="button"
          className={`${styles.btn} ${track.locked ? styles.lockOn : ""}`}
          title="鎖定"
          onClick={() => dispatch({ type: "toggleTrackLocked", trackId: track.id })}
        >
          🔒
        </button>
        <button
          type="button"
          className={styles.btn}
          title="新增同類軌"
          onClick={() => dispatch({ type: "addTrack", kind: track.kind })}
        >
          ＋
        </button>
        {canRemove && (
          <button
            type="button"
            className={styles.btn}
            title="刪除此軌"
            onClick={() => dispatch({ type: "removeTrack", trackId: track.id })}
          >
            ✕
          </button>
        )}
      </div>
    </div>
  );
}
