import { useCallback, useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import type { Selection } from "../../types";
import { useEditorState } from "./state/useEditorState";
import { useShortcuts } from "./state/useShortcuts";
import { useResizableLayout } from "./layout/useResizableLayout";
import { Splitter } from "./layout/Splitter";
import { TopBar } from "./TopBar";
import { Preview } from "./Preview";
import { LeftPanel } from "./left/LeftPanel";
import { Timeline } from "./timeline/Timeline";
import { InspectorPanel, tabForKind } from "./inspector/InspectorPanel";
import { findItem } from "./state/derive";
import styles from "./EditorPage.module.css";

const NARROW_QUERY = "(max-width: 1100px)";

/** Whether the viewport is narrow enough to collapse the left rail into a strip. */
function useIsNarrow() {
  const [narrow, setNarrow] = useState(() => window.matchMedia(NARROW_QUERY).matches);
  useEffect(() => {
    const mql = window.matchMedia(NARROW_QUERY);
    const onChange = () => setNarrow(mql.matches);
    mql.addEventListener("change", onChange);
    return () => mql.removeEventListener("change", onChange);
  }, []);
  return narrow;
}

export function EditorPage() {
  const { sessionId, clipId } = useParams();
  return <EditorView sessionId={sessionId!} clipId={clipId!} />;
}

function EditorView({ sessionId, clipId }: { sessionId: string; clipId: string }) {
  const e = useEditorState(sessionId, clipId);
  const { leftW, rightW, timelineH, onDragLeft, onDragRight, onDragTimeline } = useResizableLayout();
  const narrow = useIsNarrow();
  const [leftOpen, setLeftOpen] = useState(false);

  useShortcuts({
    onUndo: e.undo,
    onRedo: e.redo,
    onDelete: () => e.selection.length && e.dispatch({ type: "deleteSelection", selection: e.selection }),
    onTogglePlay: e.togglePlay,
  });

  // Leaving narrow mode should drop the flyout back into normal in-flow layout.
  useEffect(() => {
    if (!narrow) setLeftOpen(false);
  }, [narrow]);

  // Selecting a block on the timeline routes the inspector to the tab that edits it — a text
  // item's look is edited in 樣式, not 逐字稿 (see tabForKind). Only a single-block pick routes;
  // marquee/multi-select and video-segment picks (no matching tab) leave the tab as-is.
  const onSelectTimeline = useCallback(
    (sel: Selection[], additive: boolean, jumpToSec?: number) => {
      e.select(sel, additive, jumpToSec);
      if (sel.length !== 1 || !e.clip) return;
      // A video segment carries no track item — its only editable property is the transition,
      // which lives in the 濾鏡 tab, so route there.
      if (sel[0].trackId === "video") {
        e.setInspectorTab("filter");
        return;
      }
      const item = findItem(e.clip, sel[0]);
      if (item) e.setInspectorTab(tabForKind(item.kind));
    },
    [e.select, e.clip, e.setInspectorTab],
  );

  // Clicking a transition marker selects the transition itself (its own selection, so the marker
  // lights up rather than the adjacent segment block) and opens the 特效 tab, where the transition
  // dropdown lives.
  const onSelectSegment = useCallback(
    (segId: string, atSec: number) => {
      // Jump the playhead to the transition boundary so the preview shows where it applies.
      e.select([{ trackId: "transition", itemId: segId }], false, atSec);
      e.setInspectorTab("vfx");
    },
    [e.select, e.setInspectorTab],
  );

  // Dragging a text/sticker item straight on the preview stage routes the same way as picking it
  // on the timeline (see onSelectTimeline above).
  const onSelectPreview = useCallback(
    (sel: Selection[], additive: boolean) => {
      e.select(sel, additive);
      if (sel.length !== 1 || !e.clip) return;
      const item = findItem(e.clip, sel[0]);
      if (item) e.setInspectorTab(tabForKind(item.kind));
    },
    [e.select, e.clip, e.setInspectorTab],
  );

  // Clicking a 逐字稿 row must stay on 逐字稿 (never get bounced to 樣式) so fixing a typo is
  // never interrupted.
  const onSelectText = useCallback(
    (sel: Selection[], additive: boolean, jumpToSec?: number) => {
      e.select(sel, additive, jumpToSec);
      e.setInspectorTab("text");
    },
    [e.select, e.setInspectorTab],
  );

  if (e.loading) {
    return <div className={styles.missing}>載入中…</div>;
  }
  if (!e.session || !e.clip) {
    return (
      <div className={styles.missing}>
        找不到這支備選影片。<Link to="/">回入口頁</Link>
      </div>
    );
  }

  const leftCollapsed = narrow && !leftOpen;
  const leftClassName = [
    styles.left,
    leftCollapsed ? styles.leftNarrow : "",
    narrow && leftOpen ? styles.leftOpen : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div className={styles.page}>
      <TopBar clipTitle={e.clip.title} sessionId={sessionId} clipId={e.clip.id} />
      <div className={styles.workspace}>
        <aside className={leftClassName} style={leftCollapsed ? undefined : { width: leftW }}>
          {leftCollapsed ? (
            <button type="button" className={styles.leftToggle} onClick={() => setLeftOpen(true)}>
              備選
            </button>
          ) : (
            <>
              {narrow && (
                <button type="button" className={styles.leftClose} onClick={() => setLeftOpen(false)}>
                  ‹ 收合
                </button>
              )}
              <LeftPanel
                sessionId={sessionId}
                clips={e.clips}
                clipId={e.clip.id}
                clip={e.clip}
                onSelectClip={e.selectClip}
                applyClip={e.applyClip}
                refreshClips={e.refreshClips}
              />
            </>
          )}
        </aside>
        {!narrow && <Splitter orientation="vertical" onDrag={onDragLeft} />}
        <main className={styles.center}>
          <Preview
            clip={e.clip}
            total={e.total}
            playhead={e.playhead}
            selection={e.selection}
            onSelect={onSelectPreview}
            dispatch={e.dispatch}
            onSetPlayhead={e.setPlayhead}
            onPause={e.pause}
            saveClip={e.saveClip}
            addAssetItem={e.addAssetItem}
          />
        </main>
        <Splitter orientation="vertical" onDrag={onDragRight} />
        <aside className={styles.right} style={{ width: rightW }}>
          <InspectorPanel
            clip={e.clip}
            selection={e.selection}
            playhead={e.playhead}
            dispatch={e.dispatch}
            onSelect={onSelectText}
            addTextItem={e.addTextItem}
            tab={e.inspectorTab}
            setTab={e.setInspectorTab}
          />
        </aside>
      </div>
      <Splitter orientation="horizontal" onDrag={onDragTimeline} />
      <section className={styles.timeline} style={{ height: timelineH }}>
        <Timeline
          clip={e.clip}
          total={e.total}
          playhead={e.playhead}
          selection={e.selection}
          onSelect={onSelectTimeline}
          onSetPlayhead={e.setPlayhead}
          onSelectSegment={onSelectSegment}
          dispatch={e.dispatch}
          canUndo={e.canUndo}
          canRedo={e.canRedo}
          onUndo={e.undo}
          onRedo={e.redo}
        />
      </section>
    </div>
  );
}
