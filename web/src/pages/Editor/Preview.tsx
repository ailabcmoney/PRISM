import { useEffect, useState } from "react";
import type { Clip, Selection, TrackKind } from "../../types";
import type { EditorAction } from "./state/editorReducer";
import { usePreviewRender } from "./state/usePreviewRender";
import { fmtClock } from "../../lib/format";
import { PreviewStage } from "./PreviewStage";
import { PreviewModal } from "./PreviewModal";
import type { AssetDrag } from "./timeline/TrackLane";
import styles from "./Preview.module.css";

type Props = {
  clip: Clip;
  total: number;
  playhead: number;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean) => void;
  dispatch: (a: EditorAction) => void;
  onSetPlayhead: (sec: number) => void;
  onPause: () => void;
  saveClip: () => Promise<boolean>;
  addAssetItem: (
    kind: TrackKind,
    assetId: string,
    start: number,
    opts?: { text?: string; x?: number; y?: number },
  ) => void;
};

/** Interactive 9:16 stage + transport controls. 播放/放大走「存檔→render→播成品」：
 * 沒改動時後端內容雜湊去重＋CDN 快取 → 秒播；任何編輯（clip reference 換新）自動退回
 * canvas 即時預覽。 */
export function Preview({
  clip,
  total,
  playhead,
  selection,
  onSelect,
  dispatch,
  onSetPlayhead,
  onPause,
  saveClip,
  addAssetItem,
}: Props) {
  const [expanded, setExpanded] = useState(false);
  const [renderedUrl, setRenderedUrl] = useState<string | null>(null);
  const { ensure, phase, stage } = usePreviewRender(saveClip);

  // clip 是 immutable 更新——任何 dispatch/切 clip 都換 reference → 成品已過期，退回 canvas。
  useEffect(() => {
    setRenderedUrl(null);
  }, [clip]);

  // Sticker/vfx/filter dragged straight onto the stage from the right rail: starts at the
  // current playhead; only stickers carry x/y (vfx/filter items have no position of their own).
  function handleDropAsset(payload: AssetDrag, x: number, y: number) {
    addAssetItem(payload.kind, payload.id, playhead, payload.kind === "sticker" ? { x, y } : undefined);
  }

  async function onPlayClick() {
    if (renderedUrl) {
      setRenderedUrl(null); // 成品模式中再按 → 回編輯
      return;
    }
    const url = await ensure(clip.id);
    if (url) {
      onPause();
      setRenderedUrl(url);
    }
  }

  async function onExpandClick() {
    const url = renderedUrl ?? (await ensure(clip.id));
    if (!url) return;
    onPause();
    setRenderedUrl(url);
    setExpanded(true);
  }

  return (
    <>
      {renderedUrl && !expanded ? (
        // Wrap the finished-render video in a frame sized exactly like PreviewStage's canvas
        // (container-relative, 9:16) so it occupies the same box in both editors instead of a
        // viewport-relative size that overflows the wide pro-editor center and shrinks in the
        // narrow simple-editor column.
        <div className={styles.renderedFrame}>
          <video
            className={styles.renderedVideo}
            src={renderedUrl}
            controls
            autoPlay
            onTimeUpdate={(e) => onSetPlayhead(e.currentTarget.currentTime)}
            onEnded={() => setRenderedUrl(null)}
            ref={(v) => {
              if (v && v.currentTime === 0 && playhead > 0) v.currentTime = playhead;
            }}
          />
        </div>
      ) : (
        <PreviewStage
          clip={clip}
          playhead={playhead}
          interactive
          selection={selection}
          onSelect={onSelect}
          dispatch={dispatch}
          onDropAsset={handleDropAsset}
        />
      )}

      <div className={styles.transport}>
        <button
          type="button"
          className={styles.play}
          onClick={onPlayClick}
          disabled={phase === "preparing"}
          title={renderedUrl ? "回編輯預覽" : "輸出成品預覽"}
        >
          {phase === "preparing" ? "…" : renderedUrl ? "✕" : "▶"}
        </button>
        <div className={styles.time}>
          <span className={styles.cur}>{fmtClock(playhead)}</span>{" "}
          <span className={styles.tot}>/ {fmtClock(total)}</span>
        </div>
        {phase === "preparing" && <span className={styles.time}>{stage || "輸出預覽中…"}</span>}
        {phase === "error" && <span className={styles.time}>輸出失敗，請重試</span>}
        <div className={styles.scrub}>
          <div
            className={styles.scrubFill}
            style={{ width: `${total ? Math.min(100, (playhead / total) * 100) : 0}%` }}
          />
        </div>
        <button
          type="button"
          className={styles.expandBtn}
          title="放大預覽（成品）"
          disabled={phase === "preparing"}
          onClick={onExpandClick}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d="M8 3H3v5M16 3h5v5M21 16v5h-5M3 16v5h5" />
          </svg>
        </button>
      </div>

      {expanded && (
        <PreviewModal clip={clip} playhead={playhead} videoSrc={renderedUrl} onClose={() => setExpanded(false)} />
      )}
    </>
  );
}
