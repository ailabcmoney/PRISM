import { useParams, Link } from "react-router-dom";
import { useEditorState } from "./state/useEditorState";
import { TopBar } from "./TopBar";
import { Preview } from "./Preview";
import { Timeline } from "./timeline/Timeline";
import { AssetLibrary } from "./library/AssetLibrary";
import styles from "./EditorPage.module.css";

export function EditorPage() {
  const { sessionId, clipId } = useParams();
  return <EditorView sessionId={sessionId!} clipId={clipId!} />;
}

function EditorView({ sessionId, clipId }: { sessionId: string; clipId: string }) {
  const e = useEditorState(sessionId, clipId);

  if (!e.session || !e.clip) {
    return (
      <div className={styles.missing}>
        找不到這支備選影片。<Link to="/">回入口頁</Link>
      </div>
    );
  }

  return (
    <div className={styles.page}>
      <TopBar
        session={e.session}
        clips={e.clips}
        clipId={e.clip.id}
        onSelectClip={e.selectClip}
        onReroll={() => {}}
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
          <div className={styles.placeholder}>濾鏡 ＋ 文字面板</div>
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
        />
      </section>
    </div>
  );
}
