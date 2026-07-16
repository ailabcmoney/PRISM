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
  onSelect: (sel: Selection[], additive: boolean, jumpToSec?: number) => void;
  onSetPlayhead: (t: number) => void;
  onSelectSegment: (segId: string, atSec: number) => void;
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
  onSelectSegment,
  dispatch,
  canUndo,
  canRedo,
  onUndo,
  onRedo,
}: Props) {
  const lanesRef = useRef<HTMLDivElement>(null);
  const namesRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(600);
  const [trackH, setTrackH] = useState(DEFAULT_TRACK_H);
  const [scrubbing, setScrubbing] = useState(false);
  // Track-reorder drag (TrackHead's grip handle). toIndex is the slot among clip.tracks the
  // dragged row currently hovers over; committed as `reorderTrack` on pointerup.
  const [trackDrag, setTrackDrag] = useState<{ trackId: string; toIndex: number } | null>(null);
  const trackDragRef = useRef<{ trackId: string; toIndex: number } | null>(null);
  const { view, setView, zoomAt, scrollBy, fitAll, zoomIn, zoomOut } = useTimelineView(total);
  // onEditEnd fires when a move/resize drag ends, with the edited block's new start — the
  // playhead follows it, same as it follows a fresh selection.
  const drag = useDragEdit({ clip, view, width, playhead, selection, onSelect, dispatch, onEditEnd: onSetPlayhead });

  // Keep the playhead visible: whenever it lands outside the current view window (selection
  // jump, new item, or a drag-edit's onEditEnd — all of which call onSetPlayhead), re-center
  // the window on it. A no-op while the playhead already sits inside the window.
  useEffect(() => {
    if (playhead < view.start || playhead > view.end) {
      const span = view.end - view.start;
      setView(playhead - span / 2, span);
    }
  }, [playhead, view.start, view.end, setView]);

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
      // Best-effort only: correctness must not depend on this actually keeping pointermove
      // routed to ev.currentTarget. See the window-listener effect below for why.
      ev.currentTarget.setPointerCapture?.(ev.pointerId);
      setScrubbing(true);
      scrubTo(ev.clientX);
    },
    [scrubTo],
  );

  // Scrubbing tracks the pointer via window-level listeners instead of relying on pointer
  // capture to keep routing pointermove back to the element that received pointerdown.
  // Capture can silently fail to do that across browsers/input devices/automation environments,
  // and the playhead's own grab handle (.hitArea) is only 12px wide — once capture is lost
  // there, the cursor drifts off the hit area, no further pointermove ever fires on it, and the
  // drag deadlocks permanently. Listening on window means the scrub keeps following the cursor
  // anywhere on the page for as long as the mouse button stays down, regardless of what element
  // is currently under it.
  useEffect(() => {
    if (!scrubbing) return;
    const onMove = (ev: PointerEvent) => scrubTo(ev.clientX);
    const onEnd = () => setScrubbing(false);
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onEnd);
    // pointercancel covers the browser yanking the gesture away mid-drag (e.g. a system
    // gesture or the tab losing pointer focus) — it must stop the scrub the same way pointerup
    // does, or scrubbing would stay stuck true.
    window.addEventListener("pointercancel", onEnd);
    return () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onEnd);
      window.removeEventListener("pointercancel", onEnd);
    };
  }, [scrubbing, scrubTo]);

  const onTrackHandlePointerDown = useCallback(
    (ev: ReactPointerEvent<HTMLButtonElement>, trackId: string) => {
      if (ev.button !== 0) return;
      // Keep this from reaching .lanes/.body (which would otherwise also try to start a marquee
      // or a scroll gesture) and from triggering the row's own controls.
      ev.stopPropagation();
      ev.preventDefault();
      // Best-effort only, same as the scrub handle above — correctness relies on the
      // window-level listeners in the effect below, not on capture routing pointerup back here.
      ev.currentTarget.setPointerCapture?.(ev.pointerId);
      const fromIndex = clip.tracks.findIndex((tr) => tr.id === trackId);
      if (fromIndex < 0) return;
      const next = { trackId, toIndex: fromIndex };
      trackDragRef.current = next;
      setTrackDrag(next);
    },
    [clip.tracks],
  );

  // Track-reorder drag: window-level listeners rather than relying on the grip's own pointer
  // capture, for the same reliability reason as playhead scrubbing above (see that effect).
  useEffect(() => {
    if (!trackDrag) return;
    const onMove = (ev: PointerEvent) => {
      const namesEl = namesRef.current;
      const current = trackDragRef.current;
      if (!namesEl || !current) return;
      const rect = namesEl.getBoundingClientRect();
      // Rows read top to bottom as: ruler, the fixed video row, then clip.tracks in order —
      // subtracting both lands relY in "index among clip.tracks" space.
      const relY = ev.clientY - rect.top - RULER_H - trackH;
      const idx = Math.round(relY / trackH);
      const toIndex = Math.min(Math.max(idx, 0), clip.tracks.length - 1);
      if (current.toIndex === toIndex) return;
      const next = { trackId: current.trackId, toIndex };
      trackDragRef.current = next;
      setTrackDrag(next);
    };
    const onEnd = () => {
      const d = trackDragRef.current;
      trackDragRef.current = null;
      setTrackDrag(null);
      if (d) dispatch({ type: "reorderTrack", trackId: d.trackId, toIndex: d.toIndex });
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onEnd);
    window.addEventListener("pointercancel", onEnd);
    return () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onEnd);
      window.removeEventListener("pointercancel", onEnd);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- re-subscribing on every toIndex
    // tick (trackDrag) is intentional here, same pattern as the scrub effect keys off scrubbing.
  }, [trackDrag !== null, trackH, clip.tracks.length, dispatch]);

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
        <div className={styles.names} ref={namesRef}>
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
              onHandlePointerDown={onTrackHandlePointerDown}
              dragging={trackDrag?.trackId === tr.id}
            />
          ))}
          {/* Drop-position indicator while a grip drag is in progress — sits at the top edge of
              the clip.tracks row trackDrag.toIndex would land on (ruler + fixed video row first). */}
          {trackDrag && (
            <div className={styles.insertLine} style={{ top: RULER_H + trackH + trackDrag.toIndex * trackH }} />
          )}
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

          <div className={styles.lane} style={{ height: trackH }} data-track-id="video" data-track-kind="video">
            <VideoTrack
              clip={clip}
              view={view}
              width={width}
              selection={selection}
              onBlockPointerDown={drag.onBlockPointerDown}
              onSwap={(segId, toIndex) => dispatch({ type: "reorderSegment", segId, toIndex })}
              onSelectSegment={onSelectSegment}
            />
          </div>

          {clip.tracks.map((tr) => (
            <div
              key={tr.id}
              className={styles.lane}
              style={{ height: trackH }}
              data-track-id={tr.id}
              data-track-kind={tr.kind}
            >
              <TrackLane
                track={tr}
                view={view}
                width={width}
                selection={selection}
                onBlockPointerDown={drag.onBlockPointerDown}
                onDropAsset={(assetId, start) => {
                  dispatch({ type: "addItem", trackId: tr.id, assetId, start });
                  // The reducer may clamp the actual start to the nearest free gap, but the
                  // drop point is what the user was aiming for and is known synchronously here
                  // — good enough for the playhead jump without waiting on the next render.
                  onSetPlayhead(start);
                }}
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
            <div className={styles.hitArea} onPointerDown={onScrubPointerDown} />
          </div>
        </div>
      </div>
    </div>
  );
}
