import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { PointerEvent as ReactPointerEvent } from "react";
import type { Clip, Selection } from "../../../types";
import type { EditorAction } from "../state/editorReducer";
import { fmtClock } from "../../../lib/format";
import { useTimelineView } from "./useTimelineView";
import { useDragEdit } from "./useDragEdit";
import { t2x, x2t } from "./geometry";
import { TrackHead } from "./TrackHead";
import { TrackLane } from "./TrackLane";
import { VideoTrack } from "./VideoTrack";
import styles from "./Timeline.module.css";
import trackStyles from "./Track.module.css";

type Props = {
  clip: Clip;
  total: number;
  playhead: number;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean) => void;
  onSetPlayhead: (t: number) => void;
  dispatch: (a: EditorAction) => void;
  canUndo: boolean;
  canRedo: boolean;
  onUndo: () => void;
  onRedo: () => void;
};

const TICK_STEPS = [0.5, 1, 2, 5, 10, 15, 30, 60];
const MIN_TRACK_H = 36;
const MAX_TRACK_H = 96;
const DEFAULT_TRACK_H = 52;
const RULER_H = 22;

function tickStep(span: number, width: number) {
  for (const s of TICK_STEPS) if ((s / span) * width >= 64) return s;
  return TICK_STEPS[TICK_STEPS.length - 1];
}

/**
 * mm:ss.s — only the drag tooltip needs sub-second precision; fmtClock in lib/format.ts stays
 * mm:ss since other pages depend on that format.
 */
function fmtClockTenths(sec: number): string {
  // Round to the nearest tenth first so the minute/second split below never sees a value like
  // 59.999996 (float error) and misprints "1:60.0" instead of carrying into the next minute.
  const s = Math.round(Math.max(0, sec) * 10) / 10;
  const m = Math.floor(s / 60);
  const rem = s - m * 60;
  return `${m}:${rem.toFixed(1).padStart(4, "0")}`;
}

export function Timeline({
  clip,
  total,
  playhead,
  selection,
  onSelect,
  onSetPlayhead,
  dispatch,
  canUndo,
  canRedo,
  onUndo,
  onRedo,
}: Props) {
  const lanesRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(600);
  const [trackH, setTrackH] = useState(DEFAULT_TRACK_H);
  const [scrubbing, setScrubbing] = useState(false);
  // Mirrors `scrubbing` for reads inside onScrubPointerMove. pointermove fires continuously
  // while the cursor merely hovers the ruler/playhead — with no button held — so the handler
  // must gate on "did a pointerdown actually start a scrub" rather than react to every move.
  // A ref (not the `scrubbing` state) avoids a stale closure without adding `scrubbing` to this
  // callback's deps, which would otherwise rebind the DOM listener every drag start/end.
  const scrubbingRef = useRef(false);
  const { view, zoomAt, scrollBy, fitAll, zoomIn, zoomOut } = useTimelineView(total);
  const drag = useDragEdit({ clip, view, width, playhead, selection, onSelect, dispatch });

  // Playhead scrubbing: shared by the ruler (click-and-drag) and the playhead's own hit area
  // (grab-the-rod). Both read the current x against .lanes' own bounding box, not their own —
  // once a pointer is captured, drag events keep firing on the capturing element even far
  // outside its visual bounds, so .lanes is the one stable reference frame for the math.
  const scrubTo = useCallback(
    (clientX: number) => {
      const rect = lanesRef.current?.getBoundingClientRect();
      if (!rect) return;
      const x = clientX - rect.left;
      onSetPlayhead(Math.max(0, Math.min(total, x2t(x, view, width))));
    },
    [onSetPlayhead, total, view, width],
  );

  const onScrubPointerDown = useCallback(
    (ev: ReactPointerEvent<HTMLDivElement>) => {
      if (ev.button !== 0) return;
      // Stop this from bubbling to .lanes' onPointerDown, which would otherwise also start a
      // marquee selection (see useDragEdit.onLanePointerDown).
      ev.stopPropagation();
      ev.currentTarget.setPointerCapture(ev.pointerId);
      scrubbingRef.current = true;
      setScrubbing(true);
      scrubTo(ev.clientX);
    },
    [scrubTo],
  );

  const onScrubPointerMove = useCallback(
    (ev: ReactPointerEvent<HTMLDivElement>) => {
      // Only follow the cursor while a pointerdown actually captured it — a plain hover must
      // leave the playhead alone.
      if (!scrubbingRef.current) return;
      scrubTo(ev.clientX);
    },
    [scrubTo],
  );

  const endScrub = useCallback((ev: ReactPointerEvent<HTMLDivElement>) => {
    ev.currentTarget.releasePointerCapture?.(ev.pointerId);
    scrubbingRef.current = false;
    setScrubbing(false);
  }, []);

  // pointerup ends a normal release; pointercancel covers the browser yanking the gesture away
  // mid-drag (e.g. a system gesture or the tab losing pointer focus) — both must stop the scrub
  // the same way, or scrubbingRef could stay stuck true.
  const onScrubPointerUp = endScrub;
  const onScrubPointerCancel = endScrub;

  useLayoutEffect(() => {
    const el = lanesRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setWidth(el.clientWidth));
    ro.observe(el);
    setWidth(el.clientWidth);
    return () => ro.disconnect();
  }, []);

  // Cmd/Ctrl + wheel zooms around the cursor; Shift + wheel (or trackpad X) pans the view window.
  // A plain vertical wheel is left alone so it bubbles up to scroll .body when there are more
  // tracks than fit on screen.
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
  const selectionCount = selection.length;

  return (
    <div className={styles.wrap}>
      <div className={styles.toolbar}>
        <span>時間軸</span>
        <button type="button" className={styles.toolBtn} onClick={zoomOut} title="縮小">
          －
        </button>
        <span className={styles.zoomLabel}>{zoomFactor.toFixed(1)}×</span>
        <button type="button" className={styles.toolBtn} onClick={zoomIn} title="放大">
          ＋
        </button>
        <button type="button" className={styles.toolBtn} onClick={fitAll} title="縮放至全片長度">
          全片
        </button>
        <button type="button" className={styles.toolBtn} disabled={!canUndo} onClick={onUndo} title="復原 ⌘Z">
          ↺
        </button>
        <button type="button" className={styles.toolBtn} disabled={!canRedo} onClick={onRedo} title="重做 ⌘⇧Z">
          ↻
        </button>
        <button
          type="button"
          className={styles.toolBtn}
          disabled={!selectionCount}
          onClick={() => dispatch({ type: "deleteSelection", selection })}
          title="刪除選中 (Delete)"
        >
          🗑 {selectionCount || ""}
        </button>
        <label className={styles.trackHControl} title="軌道高度">
          <span>列高</span>
          <input
            type="range"
            min={MIN_TRACK_H}
            max={MAX_TRACK_H}
            value={trackH}
            onChange={(ev) => setTrackH(Number(ev.target.value))}
          />
        </label>
        <span className={styles.spacer}>
          成品 {fmtClock(total)}　視窗 {fmtClock(view.start)}–{fmtClock(view.end)}
        </span>
        <span>⌘/Ctrl＋滾輪縮放，Shift＋滾輪捲動</span>
      </div>

      <div className={styles.body}>
        <div className={styles.names}>
          <div className={styles.rulerCell} style={{ height: RULER_H }} />
          <TrackHead track="video" height={trackH} playhead={playhead} canRemove={false} dispatch={dispatch} />
          {clip.tracks.map((tr) => (
            <TrackHead
              key={tr.id}
              track={tr}
              height={trackH}
              playhead={playhead}
              canRemove={clip.tracks.filter((t) => t.kind === tr.kind).length > 1}
              dispatch={dispatch}
            />
          ))}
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
            style={{ height: RULER_H }}
            onPointerDown={onScrubPointerDown}
            onPointerMove={onScrubPointerMove}
            onPointerUp={onScrubPointerUp}
            onPointerCancel={onScrubPointerCancel}
          >
            {ticks.map((t) => (
              <span key={t}>
                <i className={styles.tickLine} style={{ left: t2x(t, view, width) }} />
                <span className={styles.tick} style={{ left: t2x(t, view, width) + 3 }}>
                  {fmtClock(t)}
                </span>
              </span>
            ))}
          </div>

          <div className={styles.lane} style={{ height: trackH }} data-track-id="video">
            <VideoTrack
              clip={clip}
              view={view}
              width={width}
              selection={selection}
              onBlockPointerDown={drag.onBlockPointerDown}
              onSwap={(segId, toIndex) => dispatch({ type: "reorderSegment", segId, toIndex })}
            />
          </div>

          {clip.tracks.map((tr) => (
            <div key={tr.id} className={styles.lane} style={{ height: trackH }} data-track-id={tr.id}>
              <TrackLane
                track={tr}
                view={view}
                width={width}
                selection={selection}
                onBlockPointerDown={drag.onBlockPointerDown}
                onDropAsset={(assetId, start) => dispatch({ type: "addItem", trackId: tr.id, assetId, start })}
              />
            </div>
          ))}

          {drag.marquee && (
            <div
              className={trackStyles.marquee}
              style={{ left: drag.marquee.x, top: drag.marquee.y, width: drag.marquee.w, height: drag.marquee.h }}
            />
          )}

          {drag.snapLineT != null && (
            <div className={trackStyles.snapLine} style={{ left: t2x(drag.snapLineT, view, width) }} />
          )}

          {drag.dragTooltip && (
            <div
              className={trackStyles.dragTooltip}
              style={{ left: drag.dragTooltip.x, top: drag.dragTooltip.y }}
            >
              {fmtClockTenths(drag.dragTooltip.t)}
            </div>
          )}

          {/* Spans the full scrollable content height (ruler through the last track), not just
              the visible viewport — see Timeline.module.css .playhead for why this only works
              when .lanes itself has no overflow of its own and .body owns the scrollbar. */}
          <div className={`${styles.playhead} ${scrubbing ? styles.scrubbing : ""}`} style={{ left: phX }}>
            <div className={styles.knob} />
            {/* Transparent, wider-than-the-line hit area so the rod is easy to grab without
                stealing pointer events from the blocks underneath (.playhead itself stays
                pointer-events: none). */}
            <div
              className={styles.hitArea}
              onPointerDown={onScrubPointerDown}
              onPointerMove={onScrubPointerMove}
              onPointerUp={onScrubPointerUp}
              onPointerCancel={onScrubPointerCancel}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
