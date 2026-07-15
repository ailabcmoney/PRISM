import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { useEditorState } from "./state/useEditorState";
import { useShortcuts } from "./state/useShortcuts";
import { useResizableLayout } from "./layout/useResizableLayout";
import { Splitter } from "./layout/Splitter";
import { TopBar } from "./TopBar";
import { Preview } from "./Preview";
import { LeftPanel } from "./left/LeftPanel";
import { Timeline } from "./timeline/Timeline";
import { InspectorPanel } from "./inspector/InspectorPanel";
import { CatalogsProvider } from "../../data/catalogs";
import { useRenderExport } from "../../data/useRenderExport";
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
  return (
    <CatalogsProvider>
      <EditorView sessionId={sessionId!} clipId={clipId!} />
    </CatalogsProvider>
  );
}

function EditorView({ sessionId, clipId }: { sessionId: string; clipId: string }) {
  const e = useEditorState(sessionId, clipId);
  const { leftW, rightW, timelineH, onDragLeft, onDragRight, onDragTimeline } = useResizableLayout();
  const narrow = useIsNarrow();
  const [leftOpen, setLeftOpen] = useState(false);

  const { exportClip, status } = useRenderExport();
  const exporting = status.phase === "saving" || status.phase === "rendering";
  const exportLabel =
    status.phase === "idle" || status.phase === "done"
      ? "完成 · 輸出 9:16 ›"
      : status.phase === "error"
        ? "輸出失敗，請重試"
        : status.message;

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
      <TopBar
        clipTitle={e.clip.title}
        onExport={() => exportClip(e.clip)}
        exportLabel={exportLabel}
        exporting={exporting}
      />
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
              <LeftPanel clips={e.clips} clipId={e.clip.id} onSelectClip={e.selectClip} />
            </>
          )}
        </aside>
        {!narrow && <Splitter orientation="vertical" onDrag={onDragLeft} />}
        <main className={styles.center}>
          <Preview
            clip={e.clip}
            total={e.total}
            playhead={e.playhead}
            playing={e.playing}
            onTogglePlay={e.togglePlay}
            selection={e.selection}
            onSelect={e.select}
            dispatch={e.dispatch}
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
            onSelect={e.select}
            addTextItem={e.addTextItem}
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
          onSelect={e.select}
          onSetPlayhead={e.setPlayhead}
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
