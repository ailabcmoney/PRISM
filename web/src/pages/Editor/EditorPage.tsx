import { useParams, Link } from "react-router-dom";
import { useEditorState } from "./useEditorState";
import styles from "./EditorPage.module.css";

export function EditorPage() {
  const { sessionId, clipId } = useParams();
  return <EditorView sessionId={sessionId!} clipId={clipId!} />;
}

function EditorView({ sessionId, clipId }: { sessionId: string; clipId: string }) {
  const editor = useEditorState(sessionId, clipId);

  if (!editor.session || !editor.clip) {
    return (
      <div className={styles.missing}>
        找不到這支備選影片。<Link to="/">回入口頁</Link>
      </div>
    );
  }

  return (
    <div className={styles.page}>
      <div style={{ height: "var(--topbar-h)", flex: "none", borderBottom: "1px solid var(--line)", background: "var(--panel)", display: "flex", alignItems: "center", padding: "0 18px" }}>
        頂欄：{editor.session.title} · {editor.clip.title}
      </div>
      <div className={styles.workspace}>
        <aside className={styles.left}>左：備選片 bin</aside>
        <main className={styles.center}>中：預覽（段 {editor.segIndex + 1}／{editor.clip.segments.length}）</main>
        <aside className={styles.right}>右：屬性面板</aside>
      </div>
      <section className={styles.timeline}>底部：時間軸（總長 {editor.total.toFixed(1)}s）</section>
    </div>
  );
}
