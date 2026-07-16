import { useCallback, useState } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import type { Selection } from "../../types";
import { useEditorState } from "../Editor/state/useEditorState";
import { Splitter } from "../Editor/layout/Splitter";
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

  // User-resizable panes: inspector width (right of 調整) and timeline height (bottom band).
  // Both splitters own their size here; onDrag delivers an incremental px delta.
  const [inspectorW, setInspectorW] = useState(400);
  const [timelineH, setTimelineH] = useState(300);
  const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi);
  const onDragInspector = useCallback((dx: number) => setInspectorW((w) => clamp(w - dx, 260, 680)), []);
  const onDragTimeline = useCallback((dy: number) => setTimelineH((h) => clamp(h - dy, 160, 620)), []);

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
          編輯完成 · 發布
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d="M9 6l6 6-6 6" />
          </svg>
        </button>
      </header>

      <div className={styles.body}>
        <section className={styles.previewCol}>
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
        </section>

        <section className={styles.editCol}>
          <div className={styles.adjust}>
            <div className={styles.transcript}>
              <SimpleTranscript clip={e.clip} selection={e.selection} onSelect={e.select} dispatch={e.dispatch} />
            </div>
            <Splitter orientation="vertical" onDrag={onDragInspector} className={styles.gripV} />
            <div className={styles.inspector} style={{ width: inspectorW }}>
              <SimpleInspector clip={e.clip} selection={e.selection} dispatch={e.dispatch} />
            </div>
          </div>
          <Splitter orientation="horizontal" onDrag={onDragTimeline} className={styles.gripH} />
          <div className={styles.timeline} style={{ height: timelineH }}>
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
