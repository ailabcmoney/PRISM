import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { Clip, Selection } from "../../../types";
import type { EditorAction } from "../state/editorReducer";
import { fmtClock } from "../../../lib/format";
import { useTimelineView } from "./useTimelineView";
import { useDragEdit } from "./useDragEdit";
import { t2x, x2t } from "./geometry";
import { VideoTrack } from "./VideoTrack";
import { TextTrack } from "./TextTrack";
import { StickerTrack } from "./StickerTrack";
import { VfxTrack } from "./VfxTrack";
import styles from "./Timeline.module.css";
import trackStyles from "./Track.module.css";

type Props = {
  clip: Clip;
  total: number;
  playhead: number;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean) => void;
  onSetPlayhead: (t: number) => void;
  onAddTextTrack: (kind: "subtitle" | "fancy") => void;
  onRemoveTextTrack: (trackId: string) => void;
  onAddSticker: (assetId: string, atSec: number) => void;
  onAddVfx: (effectId: string, atSec: number) => void;
  dispatch: (a: EditorAction) => void;
  onSwap: (segId: string, toIndex: number) => void;
  canUndo: boolean;
  canRedo: boolean;
  onUndo: () => void;
  onRedo: () => void;
  onDeleteSelection: () => void;
  selectionCount: number;
};

const TICK_STEPS = [0.5, 1, 2, 5, 10, 15, 30, 60];

function tickStep(span: number, width: number) {
  for (const s of TICK_STEPS) if ((s / span) * width >= 64) return s;
  return TICK_STEPS[TICK_STEPS.length - 1];
}

export function Timeline({
  clip,
  total,
  playhead,
  selection,
  onSelect,
  onSetPlayhead,
  onAddTextTrack,
  onRemoveTextTrack,
  onAddSticker,
  onAddVfx,
  dispatch,
  onSwap,
  canUndo,
  canRedo,
  onUndo,
  onRedo,
  onDeleteSelection,
  selectionCount,
}: Props) {
  const lanesRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(600);
  const { view, zoomAt, scrollBy, fitAll, zoomIn, zoomOut } = useTimelineView(total);
  const drag = useDragEdit({ clip, view, width, playhead, selection, onSelect, dispatch });

  useLayoutEffect(() => {
    const el = lanesRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setWidth(el.clientWidth));
    ro.observe(el);
    setWidth(el.clientWidth);
    return () => ro.disconnect();
  }, []);

  // Cmd/Ctrl + wheel zooms around the cursor; Shift + wheel (or trackpad X) scrolls.
  useEffect(() => {
    const el = lanesRef.current;
    if (!el) return;
    const onWheel = (ev: WheelEvent) => {
      if (ev.metaKey || ev.ctrlKey) {
        ev.preventDefault();
        const x = ev.clientX - el.getBoundingClientRect().left;
        zoomAt(ev.deltaY > 0 ? 1.15 : 0.87, x2t(x, view, width));
      } else if (ev.shiftKey || Math.abs(ev.deltaX) > Math.abs(ev.deltaY)) {
        ev.preventDefault();
        const span = view.end - view.start;
        const delta = ev.shiftKey ? ev.deltaY : ev.deltaX;
        scrollBy((delta / Math.max(1, width)) * span);
      }
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [zoomAt, scrollBy, view, width]);

  const span = view.end - view.start;
  const step = tickStep(span, width);
  const firstTick = Math.ceil(view.start / step) * step;
  const ticks: number[] = [];
  for (let t = firstTick; t <= view.end + 1e-6; t += step) ticks.push(+t.toFixed(3));

  const phX = t2x(playhead, view, width);
  const zoomFactor = total > 0 ? total / span : 1;

  return (
    <div className={styles.wrap}>
      <div className={styles.toolbar}>
        <span>時間軸</span>
        <button type="button" className={styles.toolBtn} onClick={zoomOut} title="縮小">－</button>
        <span className={styles.zoomLabel}>{zoomFactor.toFixed(1)}×</span>
        <button type="button" className={styles.toolBtn} onClick={zoomIn} title="放大">＋</button>
        <button type="button" className={styles.toolBtn} onClick={fitAll}>全片</button>
        <button type="button" className={styles.toolBtn} disabled={!canUndo} onClick={onUndo} title="復原 ⌘Z">↺</button>
        <button type="button" className={styles.toolBtn} disabled={!canRedo} onClick={onRedo} title="重做 ⌘⇧Z">↻</button>
        <button
          type="button"
          className={styles.toolBtn}
          disabled={!selectionCount}
          onClick={onDeleteSelection}
          title="刪除選中 (Delete)"
        >
          🗑 {selectionCount || ""}
        </button>
        <span className={styles.spacer}>
          成品 {fmtClock(total)}　視窗 {fmtClock(view.start)}–{fmtClock(view.end)}
        </span>
        <span>⌘/Ctrl＋滾輪縮放，Shift＋滾輪捲動</span>
      </div>

      <div className={styles.body}>
        <div className={styles.names}>
          <div className={styles.rulerCell} />
          <div className={styles.nameCell}>video</div>
          {clip.textTracks.map((t) => (
            <div key={t.id} className={styles.nameCell}>
              <span>word · {t.kind === "subtitle" ? "字幕" : "花字"}</span>
              {clip.textTracks.length > 1 && (
                <button
                  type="button"
                  className={styles.addTrack}
                  onClick={() => onRemoveTextTrack(t.id)}
                  title="刪除此文字軌"
                >
                  ✕
                </button>
              )}
            </div>
          ))}
          <div className={styles.nameCell}>
            <button type="button" className={styles.addTrack} onClick={() => onAddTextTrack("subtitle")}>＋字幕軌</button>
            <button type="button" className={styles.addTrack} onClick={() => onAddTextTrack("fancy")}>＋花字軌</button>
          </div>
          <div className={styles.nameCell}>sticker</div>
          <div className={styles.nameCell}>VFX</div>
        </div>

        <div
          className={styles.lanes}
          ref={lanesRef}
          onPointerDown={drag.onLanePointerDown}
          onPointerMove={drag.onPointerMove}
          onPointerUp={drag.onPointerUp}
        >
          <div
            className={styles.ruler}
            onClick={(ev) => {
              const x = ev.clientX - ev.currentTarget.getBoundingClientRect().left;
              onSetPlayhead(Math.max(0, Math.min(total, x2t(x, view, width))));
            }}
          >
            {ticks.map((t) => (
              <span key={t}>
                <i className={styles.tickLine} style={{ left: t2x(t, view, width) }} />
                <span className={styles.tick} style={{ left: t2x(t, view, width) + 3 }}>{fmtClock(t)}</span>
              </span>
            ))}
          </div>

          <div className={styles.lane}>
            <VideoTrack
              clip={clip}
              view={view}
              width={width}
              selection={selection}
              onBlockPointerDown={drag.onBlockPointerDown}
              onSwap={onSwap}
            />
          </div>
          {clip.textTracks.map((t) => (
            <div key={t.id} className={styles.lane} data-track-id={t.id} data-track-kind="text">
              <TextTrack
                track={t}
                view={view}
                width={width}
                selection={selection}
                onBlockPointerDown={drag.onBlockPointerDown}
              />
            </div>
          ))}
          <div className={styles.lane} />
          <div className={styles.lane}>
            <StickerTrack
              clip={clip}
              view={view}
              width={width}
              selection={selection}
              onBlockPointerDown={drag.onBlockPointerDown}
              onDropAsset={onAddSticker}
            />
          </div>
          <div className={styles.lane}>
            <VfxTrack
              clip={clip}
              view={view}
              width={width}
              selection={selection}
              onBlockPointerDown={drag.onBlockPointerDown}
              onDropAsset={onAddVfx}
            />
          </div>

          {drag.marquee && (
            <div
              className={trackStyles.marquee}
              style={{ left: drag.marquee.x, top: drag.marquee.y, width: drag.marquee.w, height: drag.marquee.h }}
            />
          )}

          <div className={styles.playhead} style={{ left: phX }}>
            <div className={styles.knob} />
          </div>
        </div>
      </div>
    </div>
  );
}
