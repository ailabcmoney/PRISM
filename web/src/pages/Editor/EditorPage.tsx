import { useParams, Link } from "react-router-dom";
import { useEditorState } from "./state/useEditorState";
import { useShortcuts } from "./state/useShortcuts";
import { TopBar } from "./TopBar";
import { Preview } from "./Preview";
import { Timeline } from "./timeline/Timeline";
import { AssetLibrary } from "./library/AssetLibrary";
import { InspectorPanel } from "./inspector/InspectorPanel";
import { FILTER_ASSETS } from "../../mock";
import styles from "./EditorPage.module.css";

export function EditorPage() {
  const { sessionId, clipId } = useParams();
  return <EditorView sessionId={sessionId!} clipId={clipId!} />;
}

function EditorView({ sessionId, clipId }: { sessionId: string; clipId: string }) {
  const e = useEditorState(sessionId, clipId);

  useShortcuts({
    onUndo: e.undo,
    onRedo: e.redo,
    onDelete: () => e.selection.length && e.dispatch({ type: "deleteSelection", selection: e.selection }),
    onTogglePlay: e.togglePlay,
  });

  if (!e.session || !e.clip) {
    return (
      <div className={styles.missing}>
        找不到這支備選影片。<Link to="/">回入口頁</Link>
      </div>
    );
  }

  // Re-roll: reassign every segment's filter (the closest analogue in the new model).
  const reroll = () => {
    if (!e.clip) return;
    e.clip.segments.forEach((seg, i) => {
      const f = FILTER_ASSETS[(i * 3 + Math.floor(performance.now())) % FILTER_ASSETS.length];
      e.dispatch({ type: "setSegmentFilter", segId: seg.id, filterId: f.id });
    });
  };

  return (
    <div className={styles.page}>
      <TopBar
        session={e.session}
        clips={e.clips}
        clipId={e.clip.id}
        onSelectClip={e.selectClip}
        onReroll={reroll}
      />
      <div className={styles.workspace}>
        <aside className={styles.left}>
          <AssetLibrary />
        </aside>
        <main className={styles.center}>
          <Preview
            clip={e.clip}
            total={e.total}
            playhead={e.playhead}
            playing={e.playing}
            onTogglePlay={e.togglePlay}
          />
        </main>
        <aside className={styles.right}>
          <InspectorPanel clip={e.clip} selection={e.selection} onDispatch={e.dispatch} onSelect={e.select} />
        </aside>
      </div>
      <section className={styles.timeline}>
        <Timeline
          clip={e.clip}
          total={e.total}
          playhead={e.playhead}
          selection={e.selection}
          onSelect={e.select}
          onSetPlayhead={e.setPlayhead}
          onAddTextTrack={(kind) => e.dispatch({ type: "addTextTrack", kind })}
          onRemoveTextTrack={(trackId) => e.dispatch({ type: "removeTextTrack", trackId })}
          onAddSticker={(assetId, atSec) => e.dispatch({ type: "addSticker", assetId, start: atSec })}
          onAddVfx={(effectId, atSec) => e.dispatch({ type: "addVfx", effectId, start: atSec })}
          dispatch={e.dispatch}
          onSwap={(segId, toIndex) => e.dispatch({ type: "reorderSegment", segId, toIndex })}
          canUndo={e.canUndo}
          canRedo={e.canRedo}
          onUndo={e.undo}
          onRedo={e.redo}
          selectionCount={e.selection.length}
          onDeleteSelection={() => e.dispatch({ type: "deleteSelection", selection: e.selection })}
        />
      </section>
    </div>
  );
}
