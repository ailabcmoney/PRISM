import type { PointerEvent as ReactPointerEvent, ReactNode } from "react";
import type { Track, TrackKind } from "../../../types";
import type { EditorAction } from "../state/editorReducer";
import styles from "./TrackHead.module.css";

/** Monochrome line icons for each track kind — stroke uses currentColor (--text-2 via .icon). */
const KIND_ICON: Record<TrackKind, ReactNode> = {
  text: (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <rect x="3" y="5" width="18" height="14" rx="2.5" />
      <path d="M7 10.5h5" />
      <path d="M7 14h10" />
    </svg>
  ),
  sticker: (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M8 3.5h8A4.5 4.5 0 0 1 20.5 8v4L12.5 20.5H8A4.5 4.5 0 0 1 3.5 16V8A4.5 4.5 0 0 1 8 3.5z" />
      <path d="M12.5 20.5V16a4 4 0 0 1 4-4h4" />
    </svg>
  ),
  vfx: (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" />
    </svg>
  ),
  filter: (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden>
      <path d="M4 6h16" />
      <circle cx="9" cy="6" r="2" fill="currentColor" stroke="none" />
      <path d="M4 12h16" />
      <circle cx="15" cy="12" r="2" fill="currentColor" stroke="none" />
      <path d="M4 18h16" />
      <circle cx="10" cy="18" r="2" fill="currentColor" stroke="none" />
    </svg>
  ),
};
const KIND_LABEL: Record<TrackKind, string> = { text: "文字", sticker: "貼圖", vfx: "特效", filter: "濾鏡" };

const VIDEO_ICON = (
  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
    <path d="M3 9.5 20 6l1 4-17 3.5z" />
    <path d="M3 9.5 21 10v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z" />
  </svg>
);

const EYE_ICON = (
  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
    <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z" />
    <circle cx="12" cy="12" r="3" />
  </svg>
);

const LOCK_ICON = (
  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
    <rect x="5" y="11" width="14" height="9" rx="2" />
    <path d="M8 11V7a4 4 0 0 1 8 0v4" />
  </svg>
);

const PLUS_ICON = (
  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden>
    <path d="M12 5v14M5 12h14" />
  </svg>
);

const CLOSE_ICON = (
  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden>
    <path d="M6 6l12 12M18 6L6 18" />
  </svg>
);

/** Six-dot drag handle used to reorder tracks — matches the other rows' monochrome line-icon style. */
const GRIP_ICON = (
  <svg width="9" height="14" viewBox="0 0 9 14" fill="currentColor" aria-hidden>
    <circle cx="2" cy="2" r="1.3" />
    <circle cx="7" cy="2" r="1.3" />
    <circle cx="2" cy="7" r="1.3" />
    <circle cx="7" cy="7" r="1.3" />
    <circle cx="2" cy="12" r="1.3" />
    <circle cx="7" cy="12" r="1.3" />
  </svg>
);

type Props = {
  /** "video" renders the fixed video-segment row; a Track renders a generic overlay row. */
  track: Track | "video";
  height: number;
  playhead: number;
  /** Hide the delete button when this is the last track of its kind (mirrors the reducer's own guard). */
  canRemove: boolean;
  dispatch: (a: EditorAction) => void;
  /** Starts a reorder drag from the grip handle. Omitted for the fixed video row, which never reorders. */
  onHandlePointerDown?: (ev: ReactPointerEvent<HTMLButtonElement>, trackId: string) => void;
  /** True while this row is the one currently being drag-reordered — dims it for feedback. */
  dragging?: boolean;
};

export function TrackHead({ track, height, playhead, canRemove, dispatch, onHandlePointerDown, dragging }: Props) {
  if (track === "video") {
    return (
      <div className={styles.row} style={{ height }}>
        {/* Keeps the icon column aligned with the reorderable rows below, which have a grip here instead. */}
        <span className={styles.gripSpacer} />
        <span className={styles.icon} title="影片">{VIDEO_ICON}</span>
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
    <div
      className={`${styles.row} ${track.hidden ? styles.hidden : ""} ${dragging ? styles.dragging : ""}`}
      style={{ height }}
    >
      <button
        type="button"
        className={styles.grip}
        title="拖曳排序軌道"
        onPointerDown={(ev) => onHandlePointerDown?.(ev, track.id)}
      >
        {GRIP_ICON}
      </button>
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
          {EYE_ICON}
        </button>
        <button
          type="button"
          className={`${styles.btn} ${track.locked ? styles.lockOn : ""}`}
          title="鎖定"
          onClick={() => dispatch({ type: "toggleTrackLocked", trackId: track.id })}
        >
          {LOCK_ICON}
        </button>
        <button
          type="button"
          className={styles.btn}
          title="新增同類軌"
          onClick={() => dispatch({ type: "addTrack", kind: track.kind, afterTrackId: track.id })}
        >
          {PLUS_ICON}
        </button>
        {canRemove && (
          <button
            type="button"
            className={styles.btn}
            title="刪除此軌"
            onClick={() => dispatch({ type: "removeTrack", trackId: track.id })}
          >
            {CLOSE_ICON}
          </button>
        )}
      </div>
    </div>
  );
}
