import { useCallback } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import type { Selection } from "../../types";
import { useEditorState } from "../Editor/state/useEditorState";
import { Preview } from "../Editor/Preview";
import { SimpleTranscript } from "./SimpleTranscript";
import { SimpleInspector } from "./SimpleInspector";
import { SimpleTimeline } from "./SimpleTimeline";
import styles from "./SimpleEditorPage.module.css";

export function SimpleEditorPage() {
  const { sessionId, clipId } = useParams();
  return <SimpleEditorView sessionId={sessionId!} clipId={clipId!} />;
}

function SimpleEditorView({ sessionId, clipId }: { sessionId: string; clipId: string }) {
  const e = useEditorState(sessionId, clipId);
  const navigate = useNavigate();

  // Selecting a block on the stage updates the shared selection, which drives both the
  // transcript row highlight and the inspector's contextual controls below.
  const onSelectPreview = useCallback(
    (sel: Selection[], additive: boolean) => e.select(sel, additive),
    [e.select],
  );

  if (e.loading) return <div className={styles.missing}>載入中…</div>;
  if (!e.session || !e.clip) {
    return (
      <div className={styles.missing}>
        找不到這支備選影片。<Link to="/">回入口頁</Link>
      </div>
    );
  }

  return (
    <div className={styles.page}>
      <header className={styles.bar}>
        <button type="button" className={styles.back} title="返回" onClick={() => navigate(-1)}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d="M15 18l-6-6 6-6" />
          </svg>
          返回
        </button>
        <div className={styles.title}>簡易編輯 · {e.clip.title}</div>
        <button type="button" className={styles.export} onClick={() => navigate(`/export/${sessionId}/${clipId}`)}>
          完成 · 輸出 9:16 ›
        </button>
      </header>

      <div className={styles.body}>
        <section className={styles.previewCol}>
          <Preview
            clip={e.clip}
            total={e.total}
            playhead={e.playhead}
            playing={e.playing}
            onTogglePlay={e.togglePlay}
            selection={e.selection}
            onSelect={onSelectPreview}
            dispatch={e.dispatch}
            addAssetItem={e.addAssetItem}
          />
        </section>

        <section className={styles.editCol}>
          <div className={styles.adjust}>
            <div className={styles.transcript}>
              <SimpleTranscript clip={e.clip} selection={e.selection} onSelect={e.select} dispatch={e.dispatch} />
            </div>
            <div className={styles.inspector}>
              <SimpleInspector clip={e.clip} selection={e.selection} dispatch={e.dispatch} />
            </div>
          </div>
          <div className={styles.timeline}>
            <SimpleTimeline
              clip={e.clip}
              total={e.total}
              playhead={e.playhead}
              selection={e.selection}
              onSelect={e.select}
              onSetPlayhead={e.setPlayhead}
              dispatch={e.dispatch}
            />
          </div>
        </section>
      </div>
    </div>
  );
}
