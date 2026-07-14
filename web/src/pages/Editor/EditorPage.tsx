import { useParams, Link } from "react-router-dom";
import { useEditorState } from "./useEditorState";
import { TopBar } from "./TopBar";
import { ClipBin } from "./ClipBin";
import { Preview } from "./Preview";
import { Inspector } from "./Inspector";
import { Timeline } from "./Timeline";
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
        onReroll={e.reroll}
      />
      <div className={styles.workspace}>
        <aside className={styles.left}>
          <ClipBin session={e.session} clips={e.clips} clipId={e.clip.id} onSelectClip={e.selectClip} />
        </aside>
        <main className={styles.center}>
          <Preview
            seg={e.seg}
            segIndex={e.segIndex}
            segCount={e.clip.segments.length}
            total={e.total}
            playhead={e.playhead}
            playing={e.playing}
            onTogglePlay={e.togglePlay}
          />
        </main>
        <aside className={styles.right}>
          <Inspector
            seg={e.seg}
            segIndex={e.segIndex}
            segCount={e.clip.segments.length}
            onPatch={e.patchSeg}
            onDelete={e.deleteSeg}
          />
        </aside>
      </div>
      <section className={styles.timeline}>
        <Timeline
          segs={e.clip.segments}
          selId={e.seg.id}
          playhead={e.playhead}
          total={e.total}
          onSelectSeg={e.selectSeg}
        />
      </section>
    </div>
  );
}
